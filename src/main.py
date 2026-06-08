import os
import sys
import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text

# Add current directory to path so imports work correctly when executing
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import Config
from src.utils.logger import setup_logger
from src.db import DatabaseManager
from src.clients.ocean_client import OceanClient
from src.clients.prospeo_client import ProspeoClient
from src.clients.eazyreach_client import EazyreachClient
from src.clients.brevo_client import BrevoClient

from src.pipeline.company_discovery import run_company_discovery
from src.pipeline.contact_discovery import run_contact_discovery
from src.pipeline.email_resolution import run_email_resolution
from src.pipeline.outreach import run_outreach

app = typer.Typer(help="Automated B2B Cold-Outreach Pipeline CLI")
console = Console()

@app.command()
def start(
    domain: str = typer.Option(
        ...,
        "--domain",
        "-d",
        help="The seed company domain (e.g., stripe.com) to trigger the lookalike outreach pipeline."
    ),
    limit: int = typer.Option(
        50,
        "--limit",
        "-l",
        help="Maximum number of lookalike companies to discover."
    ),
    delay: float = typer.Option(
        2.0,
        "--delay",
        help="Delay in seconds between sending emails to throttle delivery."
    ),
    mock: bool = typer.Option(
        False,
        "--mock",
        help="Enable mock mode for testing/demoing the pipeline without calling real APIs."
    ),
    reset: bool = typer.Option(
        False,
        "--reset",
        help="Reset the pipeline run for the given domain, clearing previous progress to start fresh."
    )
):
    """Executes the automated cold outreach pipeline starting with a seed domain."""
    console.print(Panel(
        Text(f"Initializing Outreach Pipeline for seed domain: {domain}", style="bold white"),
        title="[bold green]B2B Outbound Pipeline[/bold green]",
        border_style="green"
    ))

    # 1. Load configuration and setup logger
    try:
        config = Config.load_from_env()
    except Exception as err:
        console.print(f"[bold red]Configuration Error:[/bold red] Missing or invalid environment variables.")
        console.print(f"[yellow]{err}[/yellow]")
        console.print("Please check your [bold].env[/bold] file against [bold].env.example[/bold].")
        raise typer.Exit(code=1)

    logger = setup_logger("outreach", log_level=config.log_level)
    logger.info("Configuration loaded successfully.")

    # Override defaults with CLI flags if provided
    db_path = config.database_path
    
    # Initialize DB Manager
    db = DatabaseManager(db_path)
    logger.info(f"Database manager initialized (State: {db_path})")

    if reset:
        db.reset_run(domain)
        logger.info(f"Pipeline run for domain {domain} has been reset.")

    # Get or create pipeline run
    run_id = db.get_or_create_run(domain)
    logger.info(f"Pipeline run session retrieved. Run ID: {run_id}")

    # Initialize API Clients
    ocean_client = OceanClient(config.ocean_api_key, config.ocean_api_url)
    prospeo_client = ProspeoClient(config.prospeo_api_key, config.prospeo_api_url, config.prospeo_enrich_api_url)
    
    eazyreach_client = None
    if config.eazyreach_api_key:
        eazyreach_client = EazyreachClient(config.eazyreach_api_key, config.eazyreach_api_url)
        
    brevo_client = BrevoClient(config.brevo_api_key, config.brevo_sender_email, config.brevo_sender_name, config.brevo_api_url)

    if config.email_resolver.lower() == "eazyreach":
        email_client = eazyreach_client
    else:
        email_client = prospeo_client

    if mock:
        console.print("[yellow]! Running in MOCK Mode. No actual API requests will be made.[/yellow]")
        
        # Override OceanClient.find_lookalikes
        def mock_find_lookalikes(seed_domain: str, size: int = 50):
            from src.models.company import Company
            base_name = seed_domain.split(".")[0].capitalize()
            return [
                Company(name=f"{base_name} Competitor 1", domain=f"{base_name.lower()}-competitor-1.com", industry="Software", employee_count=100),
                Company(name=f"{base_name} Competitor 2", domain=f"{base_name.lower()}-competitor-2.com", industry="Software", employee_count=200),
                Company(name=f"{base_name} Competitor 3", domain=f"{base_name.lower()}-competitor-3.com", industry="Software", employee_count=300),
                Company(name=f"{base_name} Competitor 4", domain=f"{base_name.lower()}-competitor-4.com", industry="Software", employee_count=400),
                Company(name=f"{base_name} Competitor 5", domain=f"{base_name.lower()}-competitor-5.com", industry="Software", employee_count=500)
            ]
        ocean_client.find_lookalikes = mock_find_lookalikes
        
        # Override ProspeoClient.find_decision_makers
        def mock_find_decision_makers(domain: str):
            from src.models.contact import Contact
            import time
            domain_key = domain.split(".")[0].lower()
            suffix = str(int(time.time() * 100))[-6:]
            return [
                Contact(
                    full_name=f"Alice {domain_key.capitalize()}",
                    job_title="Founder & CEO",
                    linkedin_url=f"https://linkedin.com/in/alice-{domain_key}-{suffix}"
                ),
                Contact(
                    full_name=f"Bob {domain_key.capitalize()}",
                    job_title="CTO",
                    linkedin_url=f"https://linkedin.com/in/bob-{domain_key}-{suffix}"
                )
            ]
        prospeo_client.find_decision_makers = mock_find_decision_makers
        
        # Override resolve_email
        def mock_resolve_email(linkedin_url: str):
            parts = linkedin_url.split("/")[-1].split("-")
            name = parts[0] if parts else "contact"
            domain = parts[1] if len(parts) > 1 else "company"
            return f"{name}@{domain}.com", 0.95
        
        prospeo_client.resolve_email = mock_resolve_email
        if eazyreach_client:
            eazyreach_client.resolve_email = mock_resolve_email
        
        # Override BrevoClient.send_email
        def mock_send_email(recipient_email: str, recipient_name: str, subject: str, html_content: str):
            import time
            time.sleep(0.1)
            return True
        brevo_client.send_email = mock_send_email

    try:
        # --- Stage 1: Find Lookalike Companies ---
        console.print("\n[bold blue]Stage 1: Discovering Lookalike Companies...[/bold blue]")
        companies_count = run_company_discovery(run_id, domain, ocean_client, db)
        console.print(f"[green]+ Discovered/Loaded {companies_count} lookalike companies.[/green]")

        # --- Stage 2: Find Decision Makers ---
        console.print("\n[bold blue]Stage 2: Identifying Decision-Makers...[/bold blue]")
        contacts_count = run_contact_discovery(run_id, prospeo_client, db)
        console.print(f"[green]+ Stage 2 finished. Discovered decision makers.[/green]")

        # --- Stage 3: Resolve Work Emails ---
        console.print("\n[bold blue]Stage 3: Resolving Verified Work Emails...[/bold blue]")
        emails_count = run_email_resolution(run_id, email_client, db)
        console.print(f"[green]+ Stage 3 finished. Emails resolved.[/green]")

        # --- Safety Checkpoint Report ---
        summary = db.get_run_summary(run_id)
        
        console.print("\n")
        checkpoint_table = Table(title="[bold yellow]Safety Checkpoint: Pipeline Summary[/bold yellow]", border_style="yellow")
        checkpoint_table.add_column("Metric", style="cyan")
        checkpoint_table.add_column("Value", style="magenta")
        
        checkpoint_table.add_row("Seed Company Domain", domain)
        checkpoint_table.add_row("Total Lookalike Companies Found", str(summary["total_companies"]))
        checkpoint_table.add_row("Total Contacts Found", str(summary["total_contacts"]))
        checkpoint_table.add_row("Total Verified Emails Resolved", str(summary["total_verified_emails"]))
        checkpoint_table.add_row("Estimated Emails to be Sent", str(summary["total_verified_emails"]))
        
        console.print(checkpoint_table)

        # Show Sample Resolved Contacts
        if summary["samples"]:
            console.print("\n[bold cyan]Sample Contacts to Email:[/bold cyan]")
            sample_table = Table(border_style="cyan")
            sample_table.add_column("Name", style="green")
            sample_table.add_column("Title", style="white")
            sample_table.add_column("Company", style="yellow")
            sample_table.add_column("Email", style="blue")
            sample_table.add_column("LinkedIn Profile", style="dim")

            for s in summary["samples"]:
                sample_table.add_row(
                    s["full_name"],
                    s["job_title"],
                    s["company_name"],
                    s["email"] or "N/A",
                    s["linkedin_url"]
                )
            console.print(sample_table)
        else:
            console.print("\n[bold red]No verified emails found for outreach. Cannot proceed with sending.[/bold red]")
            db.update_run_status(run_id, "completed")
            raise typer.Exit()

        # Prompt for confirmation before sending emails
        console.print("\n")
        confirm = typer.confirm("Proceed with sending emails?", default=False)
        
        if not confirm:
            logger.info("Pipeline paused at safety checkpoint by user choice.")
            db.update_run_status(run_id, "paused")
            console.print("[bold yellow]Outreach paused. State saved. Run CLI again to resume.[/bold yellow]")
            raise typer.Exit()

        # --- Stage 4: Personalized Outreach ---
        console.print("\n[bold blue]Stage 4: Sending Personalized Cold Emails...[/bold blue]")
        sent_count = run_outreach(run_id, brevo_client, db, delay_seconds=delay)
        
        db.update_run_status(run_id, "completed")
        console.print(Panel(
            Text(f"Pipeline Executed Successfully!\nSent {sent_count} personalized outreach emails.", style="bold green"),
            border_style="green"
        ))

    except typer.Exit:
        raise
    except Exception as e:
        logger.error(f"Pipeline execution encountered a critical error: {e}")
        db.update_run_status(run_id, "failed")
        console.print(f"[bold red]Pipeline failed:[/bold red] {e}")
        raise typer.Exit(code=1)

if __name__ == "__main__":
    app()
