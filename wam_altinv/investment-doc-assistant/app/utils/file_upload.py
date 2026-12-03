"""
File upload utilities for Unity Catalog volumes.

Handles uploading files to Databricks Unity Catalog volumes.
"""

import io
import os
from typing import BinaryIO
from databricks.sdk import WorkspaceClient
from streamlit.runtime.uploaded_file_manager import UploadedFile


def upload_file_to_volume(uploaded_file: UploadedFile, volume_path: str) -> str:
    """
    Upload a file to Unity Catalog volume.
    
    Args:
        uploaded_file: Streamlit UploadedFile object containing the file data
        volume_path: Base volume path (e.g., /Volumes/catalog/schema/volume)
        
    Returns:
        Full path to the uploaded file in the volume
        
    Raises:
        RuntimeError: If authentication fails or upload fails
        ValueError: If volume path is invalid
    """
    if not volume_path.startswith("/Volumes/"):
        raise ValueError(
            f"Invalid volume path: {volume_path}. "
            "Must start with /Volumes/"
        )
    
    # Initialize Databricks client
    try:
        workspace_client = WorkspaceClient()
    except Exception as e:
        raise RuntimeError(
            f"Failed to authenticate with Databricks. "
            f"Please run 'databricks auth login'. Error: {str(e)}"
        )
    
    # Generate the full file path
    filename = uploaded_file.name
    full_path = f"{volume_path}/{filename}"
    
    try:
        # Read file contents as bytes
        file_content = uploaded_file.getvalue()
        
        # Reset the file pointer for Streamlit (in case it's used again)
        uploaded_file.seek(0)
        
        # Upload to volume using the files API
        # Wrap bytes in BytesIO to create a file-like object
        workspace_client.files.upload(
            file_path=full_path,
            contents=io.BytesIO(file_content),
            overwrite=True
        )
        
        return full_path
        
    except Exception as e:
        error_msg = str(e)
        if "404" in error_msg or "not found" in error_msg.lower():
            raise RuntimeError(
                f"Volume path not found: {volume_path}. "
                f"Please verify the volume exists in Unity Catalog."
            )
        elif "403" in error_msg or "permission" in error_msg.lower():
            raise RuntimeError(
                f"Permission denied when uploading to {volume_path}. "
                f"Please check your access permissions."
            )
        else:
            raise RuntimeError(f"Failed to upload file: {error_msg}")