"""
Gemini API Client for the Agentic RAG System
Handles text generation and embeddings using Google's Gemini API (new SDK)
"""

import os
import json
from typing import Optional, List
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Load environment variables
load_dotenv()

# Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GENERATION_MODEL = os.getenv("GENERATION_MODEL", "gemini-2.0-flash")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-004")


class GeminiClient:
    """Client for interacting with Gemini API using new SDK"""

    def __init__(self):
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY not found in environment variables")

        self.client = genai.Client(api_key=GEMINI_API_KEY)
        self.generation_model = GENERATION_MODEL
        self.embedding_model = EMBEDDING_MODEL

    async def generate_text(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: int = 2048
    ) -> str:
        """
        Generate text response using Gemini

        Args:
            prompt: The user prompt/query
            system_instruction: Optional system context
            temperature: Creativity level (0-1)
            max_tokens: Maximum response length

        Returns:
            Generated text response
        """
        try:
            # Build the full prompt
            full_prompt = prompt
            if system_instruction:
                full_prompt = f"{system_instruction}\n\n{prompt}"

            # Generate response using new SDK
            response = self.client.models.generate_content(
                model=self.generation_model,
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    temperature=temperature,
                    max_output_tokens=max_tokens,
                )
            )

            return response.text

        except Exception as e:
            print(f"Error generating text: {e}")
            raise

    async def generate_embedding(self, text: str) -> List[float]:
        """
        Generate embedding vector for text

        Args:
            text: Text to embed

        Returns:
            List of floats representing the embedding vector
        """
        try:
            response = self.client.models.embed_content(
                model=self.embedding_model,
                contents=text,
            )
            return response.embeddings[0].values

        except Exception as e:
            print(f"Error generating embedding: {e}")
            raise

    async def generate_query_embedding(self, query: str) -> List[float]:
        """
        Generate embedding for a search query (optimized for retrieval)

        Args:
            query: Search query text

        Returns:
            List of floats representing the embedding vector
        """
        try:
            response = self.client.models.embed_content(
                model=self.embedding_model,
                contents=query,
            )
            return response.embeddings[0].values

        except Exception as e:
            print(f"Error generating query embedding: {e}")
            raise

    async def classify_query(self, query: str) -> dict:
        """
        Classify a user query as deterministic, probabilistic, or hybrid

        Args:
            query: User's natural language query

        Returns:
            dict with 'type' and 'confidence' keys
        """
        classification_prompt = """You are a query classifier for a Client Management System used by Financial Advisors.

Classify the following query into one of three categories:

1. DETERMINISTIC - Queries that need exact data from database:
   - Fetching specific client details
   - Searching for clients by name/PAN/mobile/Aadhaar
   - Getting statistics (counts, totals, summaries)
   - Listing records (recent clients, active SIPs, etc.)
   - Any query with "my", "show", "list", "find", "get", "how many", "total"
   - Queries with specific IDs, names, or numbers

2. PROBABILISTIC - Queries that need knowledge/explanation:
   - "How to" questions
   - "What is" or "Explain" questions
   - Policy or process questions
   - Best practices
   - Conceptual questions about finance, KYC, SIP, etc.

3. HYBRID - Queries that need both data AND explanation:
   - "Show my clients and explain their SIP status"
   - "List pending KYC and tell me the requirements"
   - Questions combining specific data with conceptual explanation

Respond with ONLY a JSON object in this exact format:
{"type": "deterministic|probabilistic|hybrid", "confidence": 0.0-1.0, "reasoning": "brief explanation"}

Query: """

        try:
            response = await self.generate_text(
                classification_prompt + query,
                temperature=0.1  # Low temperature for consistent classification
            )

            # Parse JSON response
            response_text = response.strip()
            # Clean up response - extract JSON if wrapped in markdown
            if response_text.startswith("```"):
                lines = response_text.split("\n")
                json_lines = []
                in_json = False
                for line in lines:
                    if line.startswith("```") and not in_json:
                        in_json = True
                        continue
                    elif line.startswith("```") and in_json:
                        break
                    elif in_json:
                        json_lines.append(line)
                response_text = "\n".join(json_lines)

            result = json.loads(response_text)
            return result

        except json.JSONDecodeError:
            # Default to probabilistic if parsing fails
            return {
                "type": "probabilistic",
                "confidence": 0.5,
                "reasoning": "Failed to parse classification, defaulting to probabilistic"
            }
        except Exception as e:
            print(f"Error classifying query: {e}")
            return {
                "type": "probabilistic",
                "confidence": 0.5,
                "reasoning": f"Error during classification: {str(e)}"
            }

    async def extract_query_parameters(self, query: str, workflow_name: str, required_params: List[str]) -> dict:
        """
        Extract parameters from natural language query for N8N workflow

        Args:
            query: User's natural language query
            workflow_name: Name of the target workflow
            required_params: List of required parameter names

        Returns:
            dict of extracted parameters
        """
        extraction_prompt = f"""Extract parameters from the user query for the "{workflow_name}" operation.

Required parameters: {required_params}

Rules:
- If a parameter is a number/ID, extract the exact number
- If a parameter is a search term, extract the relevant text
- If limit is needed but not specified, default to 10
- If a parameter cannot be determined, set it to null

Respond with ONLY a JSON object with the parameter names as keys.

Query: {query}

JSON Response:"""

        try:
            response = await self.generate_text(
                extraction_prompt,
                temperature=0.1
            )

            response_text = response.strip()
            if response_text.startswith("```"):
                lines = response_text.split("\n")
                json_lines = []
                in_json = False
                for line in lines:
                    if line.startswith("```") and not in_json:
                        in_json = True
                        continue
                    elif line.startswith("```") and in_json:
                        break
                    elif in_json:
                        json_lines.append(line)
                response_text = "\n".join(json_lines)

            return json.loads(response_text)

        except Exception as e:
            print(f"Error extracting parameters: {e}")
            return {}

    async def generate_rag_response(
        self,
        query: str,
        context_chunks: List[dict],
        tenant_context: Optional[str] = None
    ) -> dict:
        """
        Generate a RAG response using retrieved context

        Args:
            query: User's question
            context_chunks: List of relevant document chunks with text and metadata
            tenant_context: Optional tenant-specific context

        Returns:
            dict with 'answer' and 'sources' keys
        """
        # Build context from chunks
        context_text = "\n\n".join([
            f"[Source {i+1}]: {chunk.get('title', 'Document')}\n{chunk['text']}"
            for i, chunk in enumerate(context_chunks)
        ])

        rag_prompt = f"""You are a helpful assistant for a Financial Advisor's Client Management System.

Answer the user's question based ONLY on the provided context. If the context doesn't contain enough information to fully answer the question, say so and provide what you can.

Context:
{context_text}

{f"Tenant Context: {tenant_context}" if tenant_context else ""}

User Question: {query}

Instructions:
1. Provide a clear, helpful answer based on the context
2. If citing specific information, mention which source it came from
3. Use bullet points or numbered lists for step-by-step processes
4. Be concise but thorough
5. If the context doesn't fully answer the question, acknowledge the limitation

Answer:"""

        try:
            answer = await self.generate_text(rag_prompt, temperature=0.3)

            # Extract source information
            sources = [
                {
                    "title": chunk.get("title", "Document"),
                    "doc_id": chunk.get("document_id"),
                    "relevance": chunk.get("similarity", 0)
                }
                for chunk in context_chunks
            ]

            return {
                "answer": answer,
                "sources": sources
            }

        except Exception as e:
            print(f"Error generating RAG response: {e}")
            raise

    async def select_workflow(self, query: str, available_workflows: List[dict]) -> dict:
        """
        Select the most appropriate N8N workflow for a deterministic query

        Args:
            query: User's natural language query
            available_workflows: List of workflow definitions with name, description, sample_queries

        Returns:
            dict with selected workflow name and extracted parameters
        """
        workflow_descriptions = "\n".join([
            f"- {w['workflow_name']}: {w['description']}\n  Sample queries: {w.get('sample_queries', [])}"
            for w in available_workflows
        ])

        selection_prompt = f"""You are a workflow selector for a Client Management System.

Available workflows:
{workflow_descriptions}

Based on the user's query, select the most appropriate workflow.

Respond with ONLY a JSON object:
{{"workflow_name": "selected_workflow_name", "confidence": 0.0-1.0}}

If no workflow matches, respond with:
{{"workflow_name": null, "confidence": 0}}

User Query: {query}

JSON Response:"""

        try:
            response = await self.generate_text(selection_prompt, temperature=0.1)

            response_text = response.strip()
            if response_text.startswith("```"):
                lines = response_text.split("\n")
                json_lines = []
                in_json = False
                for line in lines:
                    if line.startswith("```") and not in_json:
                        in_json = True
                        continue
                    elif line.startswith("```") and in_json:
                        break
                    elif in_json:
                        json_lines.append(line)
                response_text = "\n".join(json_lines)

            return json.loads(response_text)

        except Exception as e:
            print(f"Error selecting workflow: {e}")
            return {"workflow_name": None, "confidence": 0}


# Singleton instance
_gemini_client: Optional[GeminiClient] = None


def get_gemini_client() -> GeminiClient:
    """Get or create the Gemini client singleton"""
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = GeminiClient()
    return _gemini_client


# Test function
async def test_gemini_connection():
    """Test the Gemini API connection"""
    try:
        client = get_gemini_client()

        # Test text generation
        print("Testing text generation...")
        response = await client.generate_text("Say 'Hello, the connection is working!' in exactly those words.")
        print(f"Generation test: {response}")

        # Test embedding
        print("\nTesting embedding generation...")
        embedding = await client.generate_embedding("This is a test document.")
        print(f"Embedding test: Generated vector of length {len(embedding)}")

        # Test query classification
        print("\nTesting query classification...")
        classification = await client.classify_query("Show me my recent clients")
        print(f"Classification test: {classification}")

        print("\n[OK] All Gemini tests passed!")
        return True

    except Exception as e:
        print(f"\n[ERROR] Gemini test failed: {e}")
        return False


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_gemini_connection())
