"""
Chat interface component for the Knowledge Assistant.

Handles displaying conversation history and processing user queries.
Uses dependency injection to receive the Knowledge Assistant client.
"""

import streamlit as st
import os
from typing import List, Dict, Any
from urllib.parse import unquote


def _format_response(answer: str, citations: List[Dict[str, Any]]) -> str:
    """
    Format the assistant's response with citations as clickable links and source text.
    
    Args:
        answer: The answer text from the Knowledge Assistant
        citations: List of citation dictionaries with 'title' and 'url' keys
        
    Returns:
        Formatted response string with clickable citation links and source text
    """
    formatted = answer.replace("$", "\\$")
    
    if citations and len(citations) > 0:
        formatted += "\n\n**Sources:**\n"
        
        # Get Databricks host for constructing URLs
        databricks_host = os.environ.get('DATABRICKS_HOST', '').rstrip('/')
        
        for citation in citations:
            if isinstance(citation, dict):
                title = citation.get('title', '')
                url = citation.get('url', '')
                
                # Clean up display name
                display_name = title.replace('.pdf', '').replace('_', ' ') if title else 'Unknown Source'
                
                # Extract text fragment from URL if present
                text_fragment = ''
                if url and '#:~:text=' in url:
                    try:
                        fragment_encoded = url.split('#:~:text=')[1]
                        text_fragment = unquote(fragment_encoded)
                    except (IndexError, Exception):
                        text_fragment = ''
                
                # Construct proper URL by replacing localhost with actual host
                if url and databricks_host:
                    if 'localhost' in url:
                        url = url.replace('http://localhost:30003', databricks_host)
                    
                    formatted += f"- [{display_name}]({url})\n"
                else:
                    formatted += f"- {display_name}\n"
                
                # Add text fragment as a quote if available
                if text_fragment:
                    formatted += f"  > *\"{text_fragment}\"*\n"
                    
            elif isinstance(citation, str):
                formatted += f"- {citation}\n"
    
    return formatted


def render_chat(client):
    """
    Render the chat interface with conversation history.
    
    Uses dependency injection pattern - receives Knowledge Assistant client
    as a parameter rather than creating its own.
    
    Args:
        client: KnowledgeAssistantClient instance for querying the API
    """
    # Initialize session state for messages if not exists
    if "messages" not in st.session_state:
        st.session_state.messages = []
        # Add a welcome message
        st.session_state.messages.append({
            "role": "assistant",
            "content": (
                "Hello! I'm your Investment Document Knowledge Assistant. "
                "I can help you answer questions about deal docs such as loan documents, articles of incorporation, amendments, and more. "
                "Ask me about your deal terms and how they've changed over time."
            )
        })
    
    # Display conversation history
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    
    # Chat input at the bottom
    if prompt := st.chat_input("Ask a question about deal terms..."):
        # Add user message to history
        st.session_state.messages.append({
            "role": "user",
            "content": prompt
        })
        
        # Display user message immediately
        with st.chat_message("user"):
            st.markdown(prompt)
        
        # Query Knowledge Assistant and display response
        with st.chat_message("assistant"):
            try:
                # Show thinking indicator while waiting for API response
                with st.spinner("Thinking..."):
                    response_data = client.query(prompt)
                
                # Extract answer and citations
                answer = response_data.get("answer", "No answer provided")
                citations = response_data.get("citations", [])
                
                # Format and display response
                formatted_response = _format_response(answer, citations)
                st.markdown(formatted_response)
                
                # Add assistant response to history
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": formatted_response
                })
                
            except ValueError as e:
                # Invalid input error
                error_msg = f"❌ {str(e)}"
                st.error(error_msg)
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": error_msg
                })
                
            except RuntimeError as e:
                # API or authentication error
                error_msg = f"❌ **Error:** {str(e)}"
                st.error(error_msg)
                
                # Provide helpful guidance based on error type
                error_str = str(e).lower()
                if "authentication" in error_str or "auth" in error_str:
                    st.info(
                        "💡 Try running `databricks auth login` in your terminal "
                        "to refresh your credentials."
                    )
                elif "timeout" in error_str:
                    st.info("💡 The request timed out. Please try again.")
                elif "connection" in error_str:
                    st.info("💡 Check your internet connection and try again.")
                
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": error_msg
                })
                
            except Exception as e:
                # Unexpected error
                error_msg = f"❌ **Unexpected error:** {str(e)}"
                st.error(error_msg)
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": error_msg
                })
        
        # Rerun to update the display
        st.rerun()
