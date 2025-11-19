"""
Client library for MCP Bridge integration
Example usage for external applications
"""
import httpx
from typing import Any, Dict, List, Optional


class MCPBridgeClient:
    """
    Client for interacting with ADIS-Core MCP Bridge
    
    Example:
        client = MCPBridgeClient("http://localhost:8000", "your_token")
        results = await client.query("anime", "top rated shonen")
    """
    
    def __init__(self, base_url: str, api_token: str):
        self.base_url = base_url.rstrip("/")
        self.api_token = api_token
        self.client = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {api_token}"}
        )
    
    async def query(
        self,
        context: str,
        question: str,
        k: int = 5,
        min_confidence: float = 0.8,
    ) -> Dict[str, Any]:
        """
        Query memory context
        
        Args:
            context: Data context/domain
            question: User question
            k: Number of results
            min_confidence: Minimum confidence threshold
        
        Returns:
            Query response with answer, items, and provenance
        """
        
        response = await self.client.get(
            f"{self.base_url}/mcp/query",
            params={
                "context": context,
                "question": question,
                "k": k,
                "min_confidence": min_confidence,
            },
        )
        response.raise_for_status()
        return response.json()
    
    async def add_context(
        self,
        context: str,
        items: List[Dict[str, Any]],
        source_url: str = "user_provided",
    ) -> Dict[str, Any]:
        """
        Add user-provided context to memory
        
        Args:
            context: Data context/domain
            items: List of data items to add
            source_url: Source identifier
        
        Returns:
            Success response
        """
        
        response = await self.client.post(
            f"{self.base_url}/mcp/add",
            json={
                "context": context,
                "items": items,
                "source_url": source_url,
            },
        )
        response.raise_for_status()
        return response.json()
    
    async def get_status(self) -> Dict[str, Any]:
        """
        Get system status
        
        Returns:
            System health status
        """
        
        response = await self.client.get(f"{self.base_url}/mcp/status")
        response.raise_for_status()
        return response.json()
    
    async def close(self):
        """Close client connection"""
        await self.client.aclose()
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()


# Example integration for ChatGPT
class ChatGPTIntegration:
    """
    Example integration for using ADIS-Core memory with ChatGPT
    
    Usage:
        integration = ChatGPTIntegration(mcp_url, mcp_token, openai_key)
        response = await integration.chat_with_memory(
            "anime",
            "What are the best action anime?",
        )
    """
    
    def __init__(
        self,
        mcp_base_url: str,
        mcp_token: str,
        openai_api_key: str,
    ):
        self.mcp_client = MCPBridgeClient(mcp_base_url, mcp_token)
        self.openai_key = openai_api_key
        self.openai_client = httpx.AsyncClient()
    
    async def chat_with_memory(
        self,
        context: str,
        user_message: str,
    ) -> str:
        """
        Chat with OpenAI while injecting ADIS-Core memory context
        
        Args:
            context: Memory context to search
            user_message: User's message
        
        Returns:
            ChatGPT response with memory context
        """
        
        # Query memory
        memory_results = await self.mcp_client.query(
            context=context,
            question=user_message,
            k=5,
        )
        
        # Build prompt with context
        system_prompt = """You are a helpful assistant with access to a verified knowledge base.
Use the provided context to answer questions accurately.
Always cite your sources using the provenance information."""
        
        context_string = memory_results["context_string"]
        provenance = memory_results["provenance"]
        
        user_prompt = f"""Context from knowledge base:
{context_string}

Sources:
{self._format_provenance(provenance)}

User question: {user_message}"""
        
        # Call OpenAI
        response = await self.openai_client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.openai_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "gpt-4",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.7,
            },
        )
        response.raise_for_status()
        
        data = response.json()
        return data["choices"][0]["message"]["content"]
    
    def _format_provenance(self, provenance: List[Dict[str, Any]]) -> str:
        """Format provenance for prompt"""
        lines = []
        for i, prov in enumerate(provenance, 1):
            lines.append(
                f"{i}. {prov['source_name']} - {prov['source_url']} "
                f"(Confidence: {prov['confidence']:.2f})"
            )
        return "\n".join(lines)
    
    async def close(self):
        """Close connections"""
        await self.mcp_client.close()
        await self.openai_client.aclose()


# Example usage
async def example_usage():
    """Example of using MCP Bridge"""
    
    # Direct MCP usage
    async with MCPBridgeClient(
        "http://localhost:8000",
        "your_token_here"
    ) as client:
        
        # Query memory
        results = await client.query(
            context="anime",
            question="What are the highest rated anime?",
            k=5,
        )
        
        print("Answer:", results["answer"])
        print("Items found:", len(results["items"]))
        print("Provenance:", results["provenance"])
    
    # ChatGPT integration
    integration = ChatGPTIntegration(
        mcp_base_url="http://localhost:8000",
        mcp_token="your_mcp_token",
        openai_api_key="your_openai_key",
    )
    
    response = await integration.chat_with_memory(
        context="anime",
        user_message="What are the best shonen anime for beginners?",
    )
    
    print("ChatGPT Response:", response)
    
    await integration.close()


if __name__ == "__main__":
    import asyncio
    asyncio.run(example_usage())