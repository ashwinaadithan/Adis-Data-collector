"""
Rich terminal UI for ADIS-Core CLI
"""
import asyncio
import sys
from typing import Optional
import click
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.panel import Panel
from rich.tree import Tree
from rich import print as rprint
from datetime import datetime
from graph.state import AgentState, Intent
from graph.workflow import compile_workflow
from db.neon_client import get_trace, get_context_stats, get_sources_by_context
from core.db import check_db_health, init_db
from db.milvus_client import check_milvus_health
from core.model_mesh import get_model_mesh
from utils.logger import get_logger, setup_rich_logging
import uuid

console = Console()
logger = get_logger(__name__)


@click.group()
def cli():
    """ADIS-Core: Agentic Data Intelligence System"""
    setup_rich_logging()


@cli.command()
@click.argument("query")
@click.option("--context", default="general", help="Data context/domain")
@click.option("--fields", default="", help="Comma-separated required fields")
@click.option("--max-sources", default=10, help="Maximum sources to discover")
@click.option("--max-records", default=100, help="Maximum records to collect")
def collect(query: str, context: str, fields: str, max_sources: int, max_records: int):
    """
    Launch data collection workflow
    
    Example: python main.py collect "top anime 2024"
    """
    
    console.print("\n🚀 [bold cyan]ADIS-Core Data Collection[/bold cyan]")
    console.print("━" * 60 + "\n")
    
    # Create intent
    intent = Intent(
        query=query,
        context=context,
        required_fields=fields.split(",") if fields else [],
        max_sources=max_sources,
        max_records=max_records,
    )
    
    # Create initial state
    task_id = f"adis_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}"
    trace_id = uuid.uuid4().hex
    
    state = AgentState(
        task_id=task_id,
        trace_id=trace_id,
        intent=intent,
    )
    
    console.print(f"📋 Planning workflow... [dim][task_id: {task_id}][/dim]\n")
    
    # Run workflow
    asyncio.run(_run_collection(state))


async def _run_collection(state: AgentState):
    """Execute collection workflow with progress display"""
    
    from agents.supervisor_agent import SupervisorAgent
    from core.db import close_db
    
    supervisor = None
    try:
        # Compile workflow
        workflow = compile_workflow()
        
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            
            # Search phase
            search_task = progress.add_task("🔍 Searching sources...", total=None)
            
            # Execute workflow
            result = await workflow.ainvoke(state)
            
            progress.update(search_task, completed=True)
            
            # Display results
            _display_results(result)
        
        # Cleanup: shutdown background workers
        from graph.workflow import get_active_supervisor
        supervisor = get_active_supervisor()
        
    except Exception as e:
        console.print(f"\n❌ [bold red]Error:[/bold red] {e}")
        logger.error("collection_failed", error=str(e))
        sys.exit(1)
    finally:
        # Cleanup resources
        try:
            # Shutdown workers if supervisor is accessible
            if supervisor and hasattr(supervisor, 'shutdown_workers'):
                await supervisor.shutdown_workers()
            
            # Clear global supervisor reference
            from graph import workflow as workflow_module
            if workflow_module._active_supervisor == supervisor:
                workflow_module._active_supervisor = None
            
            # Close database connections
            await close_db()
            
        except Exception as e:
            logger.warning("cleanup_error", error=str(e))


def _display_results(result):
    """Display collection results - handle both dict and AgentState"""
    
    # Convert dict to AgentState if needed
    if isinstance(result, dict):
        from graph.state import AgentState
        state = AgentState.parse_obj(result)
    else:
        state = result
    
    console.print("\n" + "━" * 60)
    console.print("✅ [bold green]Collection Complete[/bold green]\n")
    
    # Summary table
    table = Table(title="Summary")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="green")
    
    # Safely access verified_records
    verified_records = getattr(state, 'verified_records', [])
    published = [r for r in verified_records if getattr(r, 'publish_to_rag', False)]
    needs_review = [r for r in verified_records if getattr(r, 'needs_review', False)]
    
    table.add_row("Records", str(len(verified_records)))
    table.add_row("Published", str(len(published)))
    table.add_row("Needs Review", str(len(needs_review)))
    
    if verified_records:
        avg_conf = sum(getattr(r, 'confidence', 0) for r in verified_records) / len(verified_records)
        table.add_row("Avg Confidence", f"{avg_conf:.2f}")
    else:
        table.add_row("Avg Confidence", "0.00")
    
    candidate_sources = getattr(state, 'candidate_sources', [])
    table.add_row("Sources", str(len(candidate_sources)))
    
    console.print(table)
    
    # Sample records
    if published:
        console.print("\n[bold]Sample Records:[/bold]")
        for i, record in enumerate(published[:3], 1):
            panel_content = ""
            record_obj = getattr(record, 'record', record)
            fields = getattr(record_obj, 'fields', {})
            
            for key, value in fields.items():
                # Truncate long values
                value_str = str(value)
                if len(value_str) > 100:
                    value_str = value_str[:97] + "..."
                panel_content += f"[cyan]{key}:[/cyan] {value_str}\n"
            
            confidence = getattr(record, 'confidence', 0)
            source_name = getattr(record_obj, 'source_name', 'Unknown')
            panel_content += f"\n[dim]Confidence: {confidence:.2f} | Source: {source_name}[/dim]"
            
            console.print(Panel(panel_content, title=f"Record {i}", border_style="green"))
    
    trace_id = getattr(state, 'trace_id', 'unknown')
    task_id = getattr(state, 'task_id', 'unknown')
    
    console.print(f"\n[dim]Trace ID: {trace_id}[/dim]")
    console.print(f"[dim]View full trace: python main.py trace {task_id}[/dim]\n")


@cli.command()
@click.argument("question")
@click.option("--context", default="general", help="Data context to search")
@click.option("-k", default=5, help="Number of results")
def ask(question: str, context: str, k: int):
    """
    Query RAG memory
    
    Example: python main.py ask "What are the highest rated anime?"
    """
    
    console.print(f"\n🔮 [bold cyan]Querying Memory[/bold cyan]")
    console.print(f"[dim]Context: {context} | Question: {question}[/dim]\n")
    
    asyncio.run(_query_rag(question, context, k))


async def _query_rag(question: str, context: str, k: int):
    """Execute RAG query"""
    
    from db.milvus_client import search_vectors
    from db.neon_client import search_items
    
    try:
        # Generate query embedding
        model_mesh = get_model_mesh()
        result = await model_mesh.route(
            task_type="embedding",
            payload={"texts": question},
        )
        query_embedding = result["result"]
        
        # Search Milvus
        from config.settings import get_settings
        settings = get_settings()
        
        search_results = await search_vectors(
            collection_name=settings.milvus_collection,
            query_vectors=[query_embedding],
            limit=k,
            filter_expr=f'context == "{context}"',
        )
        
        if not search_results or not search_results[0]:
            console.print("❌ No results found\n")
            return
        
        # Get neon_ids
        neon_ids = [hit["metadata"]["neon_id"] for hit in search_results[0]]
        
        # Fetch records
        items = await search_items(neon_ids)
        
        # Display results
        console.print(f"[bold green]Found {len(items)} results:[/bold green]\n")
        
        for i, item in enumerate(items, 1):
            content = ""
            for key, value in item["fields"].items():
                content += f"[cyan]{key}:[/cyan] {value}\n"
            content += f"\n[dim]Source: {item['source_name']} | Confidence: {item['confidence']:.2f}[/dim]"
            
            console.print(Panel(content, title=f"Result {i}", border_style="blue"))
        
        console.print()
        
    except Exception as e:
        console.print(f"❌ [bold red]Error:[/bold red] {e}\n")
        logger.error("query_failed", error=str(e))


@cli.command()
def memory():
    """List memory contexts and statistics"""
    
    console.print("\n💾 [bold cyan]Memory Contexts[/bold cyan]\n")
    
    asyncio.run(_list_memory())


async def _list_memory():
    """Display memory statistics"""
    
    try:
        stats = await get_context_stats()
        
        if not stats:
            console.print("No memory contexts found\n")
            return
        
        table = Table(title="Memory Contexts")
        table.add_column("Context", style="cyan")
        table.add_column("Records", style="green")
        table.add_column("Avg Confidence", style="yellow")
        
        for stat in stats:
            table.add_row(
                stat["context"],
                str(stat["count"]),
                f"{stat['avg_confidence']:.2f}",
            )
        
        console.print(table)
        console.print()
        
    except Exception as e:
        console.print(f"❌ [bold red]Error:[/bold red] {e}\n")


@cli.command()
@click.option("--context", default=None, help="Filter by context")
def sources(context: Optional[str]):
    """List verified sources"""
    
    console.print("\n📚 [bold cyan]Verified Sources[/bold cyan]\n")
    
    asyncio.run(_list_sources(context))


async def _list_sources(context: Optional[str]):
    """Display sources"""
    
    try:
        if context:
            source_list = await get_sources_by_context(context)
        else:
            # Get all sources
            source_list = await get_sources_by_context("anime")  # Placeholder
        
        if not source_list:
            console.print("No sources found\n")
            return
        
        table = Table(title=f"Sources{' for ' + context if context else ''}")
        table.add_column("Name", style="cyan")
        table.add_column("Type", style="yellow")
        table.add_column("Trust Score", style="green")
        
        for source in source_list:
            table.add_row(
                source["name"],
                source["source_type"],
                f"{source['trust_score']:.2f}",
            )
        
        console.print(table)
        console.print()
        
    except Exception as e:
        console.print(f"❌ [bold red]Error:[/bold red] {e}\n")


@cli.command()
@click.argument("task_id")
def trace(task_id: str):
    """View execution trace"""
    
    console.print(f"\n🔍 [bold cyan]Execution Trace[/bold cyan]")
    console.print(f"[dim]Task ID: {task_id}[/dim]\n")
    
    asyncio.run(_view_trace(task_id))


async def _view_trace(task_id: str):
    """Display execution trace"""
    
    try:
        trace_data = await get_trace(task_id)
        
        if not trace_data:
            console.print("❌ Trace not found\n")
            return
        
        # Build trace tree
        tree = Tree(f"[bold]Task: {task_id}[/bold]")
        tree.add(f"Status: {trace_data['status']}")
        tree.add(f"Created: {trace_data['created_at']}")
        
        # Agent traces
        agent_branch = tree.add("[bold]Agent Execution[/bold]")
        for agent_name, agent_data in trace_data.get("agent_trace", {}).items():
            agent_node = agent_branch.add(f"[cyan]{agent_name}[/cyan]")
            agent_node.add(f"Duration: {agent_data.get('duration', 0):.2f}s")
            
            steps = agent_data.get("steps", [])
            if steps:
                steps_node = agent_node.add(f"Steps: {len(steps)}")
                for step in steps[:3]:  # Show first 3 steps
                    steps_node.add(f"Step {step['step']}: {step['thought'][:50]}...")
        
        # Errors/Warnings
        if trace_data.get("errors"):
            error_branch = tree.add("[bold red]Errors[/bold red]")
            for error in trace_data["errors"]:
                error_branch.add(error)
        
        if trace_data.get("warnings"):
            warning_branch = tree.add("[bold yellow]Warnings[/bold yellow]")
            for warning in trace_data["warnings"]:
                warning_branch.add(warning)
        
        console.print(tree)
        console.print()
        
    except Exception as e:
        console.print(f"❌ [bold red]Error:[/bold red] {e}\n")


@cli.command()
def status():
    """Check system health"""
    
    console.print("\n🏥 [bold cyan]System Status[/bold cyan]\n")
    
    asyncio.run(_check_status())


async def _check_status():
    """Check system health"""
    
    table = Table(title="System Health")
    table.add_column("Component", style="cyan")
    table.add_column("Status", style="green")
    
    # Check NeonDB
    neon_health = await check_db_health()
    table.add_row(
        "NeonDB",
        "✅ Connected" if neon_health["status"] == "healthy" else "❌ Disconnected"
    )
    
    # Check Milvus
    milvus_health = await check_milvus_health()
    table.add_row(
        "Milvus",
        "✅ Connected" if milvus_health else "❌ Disconnected"
    )
    
    # Check Model Mesh
    model_mesh = get_model_mesh()
    model_health = await model_mesh.health_check()
    
    for model_name, is_healthy in model_health.items():
        table.add_row(
            f"Model: {model_name}",
            "✅ Healthy" if is_healthy else "❌ Unhealthy"
        )
    
    console.print(table)
    console.print()


@cli.command()
@click.option("--port", default=8000, help="Server port")
def serve(port: int):
    """Start MCP Bridge API server"""
    
    console.print(f"\n🚀 [bold cyan]Starting MCP Bridge Server[/bold cyan]")
    console.print(f"[dim]Port: {port}[/dim]\n")
    
    import uvicorn
    from api.server import app
    
    uvicorn.run(app, host="0.0.0.0", port=port)


@cli.command()
def init():
    """Initialize database"""
    
    console.print("\n🔧 [bold cyan]Initializing Database[/bold cyan]\n")
    
    asyncio.run(init_db())
    
    console.print("✅ Database initialized\n")


if __name__ == "__main__":
    cli()