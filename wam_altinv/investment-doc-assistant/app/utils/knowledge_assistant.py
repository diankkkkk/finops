"""
Client for interacting with the Databricks Knowledge Assistant API.
"""

from typing import Dict, Any, List
from openai import OpenAI
from databricks.sdk import WorkspaceClient


class KnowledgeAssistantClient:
    """Client for Knowledge Assistant API interactions using OpenAI SDK."""
    
    def __init__(self, endpoint_url: str):
        """
        Initialize the Knowledge Assistant client.
        
        Args:
            endpoint_url: The full URL of the Knowledge Assistant endpoint
                         (used to extract the endpoint name)
        """
        # Extract endpoint name from the serving-endpoints URL path.
        # e.g. ".../serving-endpoints/ka-xxxxxxxx-endpoint/invocations" -> "ka-xxxxxxxx-endpoint"
        self.endpoint_name = endpoint_url.split("/serving-endpoints/")[1].split("/")[0]
        
        # Get authentication token from Databricks SDK
        try:
            workspace_client = WorkspaceClient()
            # Verify authentication works
            workspace_client.current_user.me()
            
            # Get the token for OpenAI client
            headers = workspace_client.config.authenticate()
            auth_header = headers.get('Authorization', '')
            if auth_header.startswith('Bearer '):
                self.token = auth_header[7:]
            else:
                raise RuntimeError("Unable to retrieve authentication token")
            
            # Get the workspace host
            self.host = workspace_client.config.host.rstrip('/')
            
        except Exception as e:
            raise RuntimeError(
                f"Failed to authenticate with Databricks. "
                f"Please run 'databricks auth login' to set up authentication. Error: {str(e)}"
            )
        
        # Initialize OpenAI client with Databricks endpoint
        self.client = OpenAI(
            api_key=self.token,
            base_url=f"{self.host}/serving-endpoints"
        )
    
    def query(
        self,
        question: str,
        max_retries: int = 3,
        timeout: int = 60
    ) -> Dict[str, Any]:
        """
        Send a query to the Knowledge Assistant and return the response.
        
        Args:
            question: The user's question to send to the assistant
            max_retries: Maximum number of retry attempts (default: 3)
            timeout: Request timeout in seconds (default: 60)
            
        Returns:
            Dictionary with 'answer' and 'citations' keys
        """
        if not question or not question.strip():
            raise ValueError("Question cannot be empty")
        
        try:
            response = self.client.responses.create(
                model=self.endpoint_name,
                input=[
                    {
                        "role": "user",
                        "content": question.strip()
                    }
                ]
            )
            
            # Parse the response
            answer = " ".join(
                getattr(content, "text", "") 
                for output in response.output 
                for content in getattr(output, "content", [])
            )
            
            # Extract citations from response.output[].content[].annotations[]
            citations = []
            if hasattr(response, 'output'):
                for output in response.output:
                    for content in getattr(output, 'content', []):
                        annotations = getattr(content, 'annotations', [])
                        for annotation in annotations:
                            if hasattr(annotation, 'type') and annotation.type == 'url_citation':
                                title = getattr(annotation, 'title', '')
                                url = getattr(annotation, 'url', '')
                                if title or url:
                                    citations.append({
                                        'title': title,
                                        'url': url,
                                        'source_file': title,
                                        'doc_uri': url
                                    })
            
            # Deduplicate by title
            seen = set()
            unique_citations = []
            for c in citations:
                key = c.get('title', '')
                if key and key not in seen:
                    seen.add(key)
                    unique_citations.append(c)
            citations = unique_citations
            
            # Build raw response for debugging
            raw_response = None
            try:
                if hasattr(response, 'model_dump'):
                    raw_response = response.model_dump()
                elif hasattr(response, '__dict__'):
                    raw_response = str(response.__dict__)
                else:
                    raw_response = str(response)
            except Exception:
                raw_response = "Could not serialize response"
            
            return {
                "answer": answer.strip() if answer else "No response received from the Knowledge Assistant.",
                "citations": citations,
                "raw_response": raw_response
            }
            
        except Exception as e:
            error_msg = str(e)
            if "401" in error_msg or "authentication" in error_msg.lower():
                raise RuntimeError(
                    "Authentication failed. Please run 'databricks auth login' to refresh credentials."
                )
            elif "404" in error_msg:
                raise RuntimeError(
                    f"Knowledge Assistant endpoint not found: {self.endpoint_name}"
                )
            else:
                raise RuntimeError(f"Unexpected error: {error_msg}")
    
    def _parse_citations(self, citations_data) -> List[Dict[str, Any]]:
        """
        Parse citations from various possible formats.
        
        Args:
            citations_data: Raw citations data from the API response
            
        Returns:
            List of citation dictionaries with standardized fields
        """
        if not citations_data:
            return []
        
        if not isinstance(citations_data, (list, tuple)):
            citations_data = [citations_data]
        
        parsed = []
        for item in citations_data:
            try:
                if isinstance(item, str):
                    parsed.append({'doc_uri': item, 'source_file': item.split('/')[-1]})
                elif isinstance(item, dict):
                    doc_uri = item.get('doc_uri') or item.get('uri') or item.get('url') or item.get('path', '')
                    source_file = item.get('source_file') or item.get('filename') or item.get('name', '')
                    if not source_file and doc_uri:
                        source_file = doc_uri.split('/')[-1]
                    parsed.append({
                        'doc_uri': doc_uri,
                        'source_file': source_file,
                        'text': item.get('text') or item.get('snippet', '')
                    })
                elif hasattr(item, 'doc_uri') or hasattr(item, 'uri'):
                    doc_uri = getattr(item, 'doc_uri', None) or getattr(item, 'uri', None) or getattr(item, 'path', '')
                    source_file = getattr(item, 'source_file', None) or getattr(item, 'filename', '')
                    if not source_file and doc_uri:
                        source_file = doc_uri.split('/')[-1]
                    parsed.append({
                        'doc_uri': doc_uri,
                        'source_file': source_file,
                        'text': getattr(item, 'text', '') or getattr(item, 'snippet', '')
                    })
            except Exception:
                # Skip citations that fail to parse
                continue
        
        return parsed