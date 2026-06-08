import sqlite3
import os
from typing import List, Dict, Any, Optional, Tuple

class DatabaseManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Initializes database schema if tables do not exist."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            
            # 1. Pipeline Runs Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS pipeline_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    seed_domain TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL, -- 'running', 'paused', 'completed', 'failed'
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 2. Discovered Companies Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS discovered_companies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL,
                    domain TEXT NOT NULL,
                    name TEXT NOT NULL,
                    industry TEXT,
                    employee_count INTEGER,
                    status TEXT DEFAULT 'pending', -- 'pending', 'processed', 'failed'
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (run_id) REFERENCES pipeline_runs(id),
                    UNIQUE(run_id, domain)
                )
            """)
            
            # 3. Discovered Contacts Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS discovered_contacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    company_id INTEGER NOT NULL,
                    full_name TEXT NOT NULL,
                    job_title TEXT NOT NULL,
                    linkedin_url TEXT UNIQUE NOT NULL,
                    email TEXT,
                    confidence_score REAL,
                    resolution_status TEXT DEFAULT 'pending', -- 'pending', 'resolved', 'failed', 'invalid'
                    outreach_status TEXT DEFAULT 'pending', -- 'pending', 'sent', 'failed'
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (company_id) REFERENCES discovered_companies(id)
                )
            """)
            conn.commit()
        finally:
            conn.close()

    def reset_run(self, seed_domain: str):
        """Resets (deletes) an existing run and all its associated companies/contacts to start fresh."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM pipeline_runs WHERE seed_domain = ?", (seed_domain,))
            row = cursor.fetchone()
            if row:
                run_id = row["id"]
                # Delete contacts associated with companies of this run
                cursor.execute(
                    """
                    DELETE FROM discovered_contacts 
                    WHERE company_id IN (SELECT id FROM discovered_companies WHERE run_id = ?)
                    """,
                    (run_id,)
                )
                # Delete companies associated with this run
                cursor.execute("DELETE FROM discovered_companies WHERE run_id = ?", (run_id,))
                # Delete the run
                cursor.execute("DELETE FROM pipeline_runs WHERE id = ?", (run_id,))
                conn.commit()
        finally:
            conn.close()

    def get_or_create_run(self, seed_domain: str) -> int:
        """Retrieves an existing run ID or creates a new run entry."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM pipeline_runs WHERE seed_domain = ?", (seed_domain,))
            row = cursor.fetchone()
            if row:
                # Update status back to running if it was paused or failed
                cursor.execute(
                    "UPDATE pipeline_runs SET status = 'running', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (row["id"],)
                )
                conn.commit()
                return row["id"]
            
            cursor.execute(
                "INSERT INTO pipeline_runs (seed_domain, status) VALUES (?, 'running')",
                (seed_domain,)
            )
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def update_run_status(self, run_id: int, status: str):
        """Updates the status of a pipeline run."""
        conn = self._get_connection()
        try:
            conn.execute(
                "UPDATE pipeline_runs SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (status, run_id)
            )
            conn.commit()
        finally:
            conn.close()

    # --- Stage 1: Discovered Companies ---
    def save_companies(self, run_id: int, companies: List[Dict[str, Any]]) -> int:
        """Saves discovered companies. Skips duplicates via INSERT OR IGNORE."""
        saved_count = 0
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            for company in companies:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO discovered_companies 
                    (run_id, domain, name, industry, employee_count) 
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        company["domain"].lower().strip(),
                        company["name"],
                        company.get("industry"),
                        company.get("employee_count")
                    )
                )
                if cursor.rowcount > 0:
                    saved_count += 1
            conn.commit()
            return saved_count
        finally:
            conn.close()

    def get_companies(self, run_id: int) -> List[Dict[str, Any]]:
        """Retrieves all companies associated with a run."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM discovered_companies WHERE run_id = ?", (run_id,))
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def get_pending_companies(self, run_id: int) -> List[Dict[str, Any]]:
        """Retrieves companies that have not yet had their contacts discovered."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM discovered_companies WHERE run_id = ? AND status = 'pending'",
                (run_id,)
            )
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def reset_failed_companies(self, run_id: int):
        """Resets companies with 'failed' status back to 'pending' so they are retried."""
        conn = self._get_connection()
        try:
            conn.execute(
                "UPDATE discovered_companies SET status = 'pending' WHERE run_id = ? AND status = 'failed'",
                (run_id,)
            )
            conn.commit()
        finally:
            conn.close()

    def update_company_status(self, company_id: int, status: str):
        """Updates the status of a company (e.g. 'processed', 'failed')."""
        conn = self._get_connection()
        try:
            conn.execute(
                "UPDATE discovered_companies SET status = ? WHERE id = ?",
                (status, company_id)
            )
            conn.commit()
        finally:
            conn.close()

    # --- Stage 2: Discovered Contacts ---
    def save_contacts(self, company_id: int, contacts: List[Dict[str, Any]]) -> int:
        """Saves discovered decision-maker contacts. Skips duplicates via INSERT OR IGNORE."""
        saved_count = 0
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            for contact in contacts:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO discovered_contacts 
                    (company_id, full_name, job_title, linkedin_url) 
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        company_id,
                        contact["full_name"],
                        contact["job_title"],
                        contact["linkedin_url"].strip()
                    )
                )
                if cursor.rowcount > 0:
                    saved_count += 1
            conn.commit()
            return saved_count
        finally:
            conn.close()

    def get_pending_contacts(self, run_id: int) -> List[Dict[str, Any]]:
        """Retrieves contacts whose emails have not yet been resolved."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT dc.*, co.name as company_name, co.domain as company_domain
                FROM discovered_contacts dc
                JOIN discovered_companies co ON dc.company_id = co.id
                WHERE co.run_id = ? AND dc.resolution_status = 'pending'
                """,
                (run_id,)
            )
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    # --- Stage 3: Email Resolution ---
    def update_contact_email(self, contact_id: int, email: Optional[str], score: Optional[float], status: str):
        """Updates resolved email status and confidence score."""
        conn = self._get_connection()
        try:
            conn.execute(
                """
                UPDATE discovered_contacts 
                SET email = ?, confidence_score = ?, resolution_status = ? 
                WHERE id = ?
                """,
                (email, score, status, contact_id)
            )
            conn.commit()
        finally:
            conn.close()

    def get_resolved_contacts_for_outreach(self, run_id: int) -> List[Dict[str, Any]]:
        """Retrieves contacts with verified emails that have not yet received outreach."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT dc.*, co.name as company_name, co.domain as company_domain
                FROM discovered_contacts dc
                JOIN discovered_companies co ON dc.company_id = co.id
                WHERE co.run_id = ? AND dc.resolution_status = 'resolved' AND dc.outreach_status = 'pending'
                """,
                (run_id,)
            )
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    # --- Stage 4: Email Outreach ---
    def update_contact_outreach(self, contact_id: int, status: str):
        """Updates outreach status for a contact."""
        conn = self._get_connection()
        try:
            conn.execute(
                "UPDATE discovered_contacts SET outreach_status = ? WHERE id = ?",
                (status, contact_id)
            )
            conn.commit()
        finally:
            conn.close()

    # --- Safety Checkpoint Summary ---
    def get_run_summary(self, run_id: int) -> Dict[str, Any]:
        """Gathers summary statistics for a pipeline run."""
        conn = self._get_connection()
        try:
            cursor = conn.cursor()
            
            # Total Lookalikes
            cursor.execute("SELECT COUNT(*) FROM discovered_companies WHERE run_id = ?", (run_id,))
            total_companies = cursor.fetchone()[0]
            
            # Total Contacts Found
            cursor.execute(
                """
                SELECT COUNT(*) FROM discovered_contacts dc
                JOIN discovered_companies co ON dc.company_id = co.id
                WHERE co.run_id = ?
                """,
                (run_id,)
            )
            total_contacts = cursor.fetchone()[0]
            
            # Total Verified Emails Found
            cursor.execute(
                """
                SELECT COUNT(*) FROM discovered_contacts dc
                JOIN discovered_companies co ON dc.company_id = co.id
                WHERE co.run_id = ? AND dc.resolution_status = 'resolved'
                """,
                (run_id,)
            )
            total_verified_emails = cursor.fetchone()[0]

            # Sample contacts (up to 5)
            cursor.execute(
                """
                SELECT dc.full_name, dc.job_title, co.name as company_name, dc.linkedin_url, dc.email
                FROM discovered_contacts dc
                JOIN discovered_companies co ON dc.company_id = co.id
                WHERE co.run_id = ? AND dc.resolution_status = 'resolved'
                LIMIT 5
                """,
                (run_id,)
            )
            samples = [dict(row) for row in cursor.fetchall()]
            
            return {
                "total_companies": total_companies,
                "total_contacts": total_contacts,
                "total_verified_emails": total_verified_emails,
                "samples": samples
            }
        finally:
            conn.close()
