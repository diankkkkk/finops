import os
import io
import json
import warnings
import pandas as pd
import streamlit as st

# dbdemos_tracker calls Streamlit's deprecated _get_websocket_headers, which renders a
# yellow deprecation banner in the app body (a Streamlit st.warning, not a Python warning,
# so warnings.filterwarnings can't hush it). Replace it with a quiet shim that returns the
# same headers via the supported st.context.headers API, before the tracker imports it.
warnings.filterwarnings("ignore", message=".*_get_websocket_headers.*")
try:
    import streamlit.web.server.websocket_headers as _wsh

    def _quiet_websocket_headers():
        try:
            return dict(st.context.headers)
        except Exception:
            return {}

    _wsh._get_websocket_headers = _quiet_websocket_headers
except Exception:
    pass

from databricks import sql
from databricks.sdk.core import Config
from databricks.sdk import WorkspaceClient
from dotenv import load_dotenv
from dbdemos_tracker import Tracker

# 🔹 Genie helpers (Step 1 file you already replaced)
from genie_embedding import (
    get_genie_space_id,
    new_genie_conversation,
    continue_genie_conversation,
)

# ------------------------ Databricks SQL Helpers ------------------------

# Get the environment variables
load_dotenv()
ENVIRONMENT = os.getenv("ENV", "prod")  # Default to 'prod' if ENV is not set
DATABRICKS_CLI_PROFILE = os.getenv("DATABRICKS_CLI_PROFILE", "DEFAULT")

# Check for warehouse ID with helpful error message
warehouse_id = os.getenv("DATABRICKS_WAREHOUSE_ID")
if not warehouse_id:
    st.error("⚠️ DATABRICKS_WAREHOUSE_ID is not configured. Please set this in app.yaml or contact your administrator.")
    st.info("The Data Assistant (Genie) will still work, but SQL queries in the Clustering Model tab will not function.")

# Initialize Config appropriately for the environment
config: Config = None
workspace_client: WorkspaceClient = None
current_user = None

if ENVIRONMENT == "dev":
    config = Config(profile=DATABRICKS_CLI_PROFILE)
else:
    # Production: use user token from headers
    config = Config(profile=None, config_file=None)

cfg = config

# Get current user information
try:
    if ENVIRONMENT == "dev":
        # In dev, use the WorkspaceClient to get current user
        try:
            workspace_client = WorkspaceClient(config=config)
            user_info = workspace_client.current_user.me()
            current_user = user_info.display_name or user_info.user_name
        except Exception as e:
            # Debug: see what's happening
            # st.write(f"Dev user fetch error: {e}")
            pass
    else:
        # In production, try multiple methods to get user from context
        try:
            # Method 1: Try st.context.headers
            if hasattr(st, 'context') and hasattr(st.context, 'headers'):
                headers = st.context.headers
                # Try various header names
                for header_name in [
                    "X-Forwarded-Preferred-Username",
                    "X-Forwarded-User", 
                    "X-Forwarded-Email",
                    "Referer-User-Name",
                    "X-User",
                    "Remote-User"
                ]:
                    if header_name in headers:
                        current_user = headers[header_name]
                        if current_user:
                            break
        except Exception as e:
            # Debug: uncomment to see errors
            # st.write(f"Header fetch error: {e}")
            pass
        
        # Method 2: Try to use WorkspaceClient with token from headers
        if not current_user:
            try:
                if hasattr(st, 'context') and hasattr(st.context, 'headers'):
                    user_token = st.context.headers.get("X-Forwarded-Access-Token")
                    if user_token:
                        from databricks.sdk import WorkspaceClient
                        w = WorkspaceClient(host=cfg.host, token=user_token)
                        user_info = w.current_user.me()
                        current_user = user_info.display_name or user_info.user_name
            except Exception as e:
                # Debug: uncomment to see errors
                # st.write(f"WorkspaceClient fetch error: {e}")
                pass
except Exception as e:
    # Debug: uncomment to see errors
    # st.write(f"User fetch error: {e}")
    pass

# Default to "User" if we couldn't determine the current user
if not current_user:
    current_user = "User"

def sql_query_with_service_principal(query: str) -> pd.DataFrame:
    """Execute SQL query using user authorization token."""
    if ENVIRONMENT == "dev":
        # Development: use credentials from config/profile
        with sql.connect(
            server_hostname=cfg.host,
            http_path=f"/sql/1.0/warehouses/{warehouse_id}",
            credentials_provider=lambda: cfg.authenticate
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(query)
                return cursor.fetchall_arrow().to_pandas()
    else:
        # Production: Get user token from Databricks Apps
        user_token = st.context.headers.get("X-Forwarded-Access-Token")
        if not user_token:
            raise RuntimeError("No user token available in request headers")

        return sql_query_with_user_token(query, user_token)

def sql_query_with_user_token(query: str, user_token: str) -> pd.DataFrame:
    with sql.connect(
        server_hostname=cfg.host,
        http_path=f"/sql/1.0/warehouses/{warehouse_id}",
        access_token=user_token
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(query)
            return cursor.fetchall_arrow().to_pandas()

# ------------------------ Streamlit App ------------------------

st.set_page_config(
    layout="wide",
    page_title="Life Insurance Analytics",
    page_icon="🏠"
)

# Initialize usage tracker
Tracker.setup_streamlit_tracker("ins-hyperpersonalization", demo_catalog_id="10160")
Tracker.track_streamlit_event("/home")

# Note: Removed theme override as it was breaking dataframe rendering

# Custom CSS for styling
st.markdown("""
<style>
    /* Main color scheme */
    :root {
        --primary-color: #1f4e78;
        --secondary-color: #5b9bd5;
    }
    
    /* Sidebar styling */
    [data-testid="stSidebar"] {
        background-color: #e8eaed;
    }
    
    /* Radio button styling for navigation */
    [data-testid="stSidebar"] .stRadio > label {
        color: #1f4e78 !important;
        font-weight: 500;
        font-size: 15px;
    }
    
    [data-testid="stSidebar"] .stRadio > div {
        gap: 0.5rem;
    }
    
    [data-testid="stSidebar"] .stRadio label[data-baseweb="radio"] {
        background-color: transparent;
        padding: 8px 12px;
        border-radius: 6px;
    }
    
    [data-testid="stSidebar"] .stRadio label[data-baseweb="radio"]:hover {
        background-color: #e8f4f8;
    }
    
    [data-testid="stSidebar"] .stRadio label[data-baseweb="radio"] > div:first-child {
        color: #1f4e78 !important;
    }
    
    [data-testid="stSidebar"] .stRadio label[data-baseweb="radio"] span {
        color: #1f4e78 !important;
        font-size: 14px !important;
    }
    
    /* Logo styling */
    .logo-container {
        text-align: center;
        padding: 20px 0;
        margin-bottom: 20px;
        border-bottom: 2px solid #e0e0e0;
    }
    
    .logo-text {
        font-size: 24px;
        font-weight: 700;
        color: #1f4e78;
        margin: 0;
    }
    
    .logo-subtitle {
        font-size: 14px;
        color: #666;
        margin-top: 5px;
    }
    
    /* Powered by section */
    .powered-by {
        position: fixed;
        bottom: 20px;
        left: 20px;
        width: 250px;
        padding: 15px;
        background-color: white;
        border-radius: 8px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        font-size: 12px;
        color: #666;
    }
    
    .powered-by-text {
        margin-bottom: 8px;
        font-weight: 500;
    }
    
    /* User info */
    .user-info {
        background-color: #e8f4f8;
        padding: 12px 20px;
        border-radius: 8px;
        margin-bottom: 20px;
        font-size: 14px;
        color: #1f4e78;
    }
    
    /* Button styling */
    .stButton>button {
        background-color: #1f4e78;
        color: white;
        border-radius: 6px;
    }
    
    .stButton>button:hover {
        background-color: #5b9bd5;
    }
    
    /* Main content area - Light gray background (lighter than sidebar) */
    .main .block-container {
        background-color: #fafbfc;
        padding-left: 6rem !important;
        padding-right: 6rem !important;
        padding-top: 2rem !important;
        padding-bottom: 2rem !important;
        max-width: 100vw !important;
        box-sizing: border-box !important;
    }
    
    /* Overall app background */
    .stApp {
        background-color: #f8f9fa;
    }
    
    /* Ensure all tabs have the same light gray background */
    section.main > div {
        background-color: #fafbfc !important;
    }
    
    section.main {
        max-width: 100vw !important;
        overflow-x: hidden !important;
    }
    
    /* Headers in main content (target both legacy .main and current stMain testid) */
    .main h1, .main h2, .main h3, .main h4, .main h5, .main h6,
    [data-testid="stMain"] h1, [data-testid="stMain"] h2, [data-testid="stMain"] h3,
    [data-testid="stMain"] h4, [data-testid="stMain"] h5, [data-testid="stMain"] h6,
    [data-testid="stHeading"], [data-testid="stMarkdownContainer"] h1,
    [data-testid="stMarkdownContainer"] h2, [data-testid="stMarkdownContainer"] h3 {
        color: #1f4e78 !important;
    }

    /* Text color in main content */
    .main p, .main div, .main span, .main label,
    [data-testid="stMain"] p, [data-testid="stMain"] li,
    [data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {
        color: #333333 !important;
    }
    
    /* Dataframes and tables - minimal styling to keep them visible */
    .main [data-testid="stDataFrame"] {
        background-color: transparent;
    }
    
    /* HTML table styling for light theme */
    .main table {
        width: 100%;
        border-collapse: collapse;
        background-color: white;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.1);
        border-radius: 8px;
        overflow: hidden;
    }
    
    .main table thead {
        background-color: #f0f2f5;
    }
    
    .main table thead th {
        padding: 12px 16px;
        text-align: left;
        font-weight: 600;
        color: #1f4e78;
        border-bottom: 2px solid #dee2e6;
        font-size: 14px;
    }
    
    .main table tbody tr {
        border-bottom: 1px solid #e9ecef;
    }
    
    .main table tbody tr:nth-child(even) {
        background-color: #f8f9fa;
    }
    
    .main table tbody tr:hover {
        background-color: #e8f4f8;
    }
    
    .main table tbody td {
        padding: 12px 16px;
        color: #333333;
        font-size: 14px;
    }
    
    .main table tbody tr:last-child {
        border-bottom: none;
    }
    
    /* Info, success, warning boxes */
    .main .stAlert {
        background-color: #e8f4f8;
        color: #1f4e78;
    }
    
    /* Markdown text */
    .main .stMarkdown {
        color: #333333;
    }
    
    /* Remove black header bar */
    header[data-testid="stHeader"] {
        background-color: transparent !important;
    }
    
    /* Fix text input fields (light mode) */
    .main input[type="text"], 
    .main textarea,
    .main .stTextInput input,
    .main .stTextArea textarea {
        background-color: white !important;
        color: #333333 !important;
        border: 1px solid #d0d0d0 !important;
    }
    
    /* Fix select/dropdown (light mode) */
    .main select,
    .main .stSelectbox select,
    .main [data-baseweb="select"] {
        background-color: white !important;
        color: #333333 !important;
    }
    
    .main [data-baseweb="select"] > div {
        background-color: white !important;
        color: #333333 !important;
    }
    
    /* Ensure button text is white - MAXIMUM SPECIFICITY */
    .main .stButton > button,
    .main .stButton button,
    .main button[kind="primary"],
    .main button[kind="secondary"],
    .main button,
    button[data-testid="baseButton-secondary"],
    button[data-testid="baseButton-primary"],
    .stButton button p,
    .stButton button span,
    .stButton button div {
        color: white !important;
    }
    
    /* Dataframes - minimal styling to keep them visible */
    
    /* Regular HTML tables */
    .main table {
        background-color: white !important;
        color: #333333 !important;
    }
    
    .main thead th,
    .main th {
        background-color: #f0f0f0 !important;
        color: #1f4e78 !important;
        font-weight: 600 !important;
    }
    
    .main tbody,
    .main tr,
    .main td {
        background-color: white !important;
        color: #333333 !important;
    }
    
    /* Plotly charts - force light mode */
    .main .js-plotly-plot,
    .main .plotly {
        background-color: white !important;
    }
    
    .main .js-plotly-plot .plotly .bg,
    .main .js-plotly-plot .plotly .gridlayer {
        fill: white !important;
    }
    
    /* Prevent horizontal overflow */
    .stApp {
        overflow-x: hidden !important;
        max-width: 100vw !important;
    }
    
    /* Chat interface improvements */
    [data-testid="stChatMessageContainer"] {
        max-width: 100% !important;
        padding: 0 !important;
        box-sizing: border-box !important;
    }
    
    /* Base message styling */
    [data-testid="stChatMessage"] {
        margin-bottom: 1.5rem !important;
        padding: 1rem 1.5rem !important;
        border-radius: 18px !important;
        max-width: 75% !important;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08) !important;
        word-wrap: break-word !important;
        overflow-wrap: break-word !important;
    }
    
    /* User messages - Light blue bubbles aligned right */
    /* Multiple selectors for better compatibility */
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]),
    [data-testid="stChatMessage"]:has(img[alt*="user" i]),
    [data-testid="stChatMessage"]:has(svg[class*="user" i]) {
        background-color: #d0e8f5 !important;
        margin-left: auto !important;
        margin-right: 0 !important;
        border-bottom-right-radius: 4px !important;
        border: 1px solid #b8dced !important;
    }
    
    /* User message text color */
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) p,
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) span,
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) div,
    [data-testid="stChatMessage"]:has(img[alt*="user" i]) p,
    [data-testid="stChatMessage"]:has(img[alt*="user" i]) span,
    [data-testid="stChatMessage"]:has(img[alt*="user" i]) div,
    [data-testid="stChatMessage"]:has(svg[class*="user" i]) p,
    [data-testid="stChatMessage"]:has(svg[class*="user" i]) span,
    [data-testid="stChatMessage"]:has(svg[class*="user" i]) div {
        color: #1f4e78 !important;
    }
    
    /* Assistant messages - Light gray/white bubbles aligned left */
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]),
    [data-testid="stChatMessage"]:has(img[alt*="assistant" i]),
    [data-testid="stChatMessage"]:has(svg[class*="assistant" i]) {
        background-color: #f8f9fa !important;
        margin-left: 0 !important;
        margin-right: auto !important;
        border: 1px solid #e9ecef !important;
        border-bottom-left-radius: 4px !important;
    }
    
    /* Assistant message text color */
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) p,
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) span,
    [data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) div,
    [data-testid="stChatMessage"]:has(img[alt*="assistant" i]) p,
    [data-testid="stChatMessage"]:has(img[alt*="assistant" i]) span,
    [data-testid="stChatMessage"]:has(img[alt*="assistant" i]) div,
    [data-testid="stChatMessage"]:has(svg[class*="assistant" i]) p,
    [data-testid="stChatMessage"]:has(svg[class*="assistant" i]) span,
    [data-testid="stChatMessage"]:has(svg[class*="assistant" i]) div {
        color: #333333 !important;
    }
    
    /* Hide avatars for cleaner bubble appearance */
    [data-testid="stChatMessage"] [data-testid="stAvatar"] {
        display: none !important;
    }
    
    /* Chat input styling - force it to stay within bounds */
    [data-testid="stChatInput"] {
        max-width: 100% !important;
        padding: 0 !important;
        margin: 0 !important;
        box-sizing: border-box !important;
    }
    
    [data-testid="stChatInput"] > div {
        max-width: 100% !important;
        box-sizing: border-box !important;
    }
    
    [data-testid="stChatInput"] textarea {
        background-color: white !important;
        border: 2px solid #d0d0d0 !important;
        border-radius: 12px !important;
        color: #333333 !important;
        padding: 12px 16px !important;
        max-width: 100% !important;
        box-sizing: border-box !important;
    }
    
    [data-testid="stChatInput"] textarea:focus {
        border-color: #1f4e78 !important;
        box-shadow: 0 0 0 3px rgba(31, 78, 120, 0.1) !important;
    }
    
    /* Ensure bottom bar container respects bounds */
    [data-testid="stBottom"] {
        max-width: 100vw !important;
        padding-left: 6rem !important;
        padding-right: 6rem !important;
        box-sizing: border-box !important;
        left: 0 !important;
        right: 0 !important;
        width: 100vw !important;
        background-color: #fafbfc !important;
        background: #fafbfc !important;
        border-top: 1px solid #e8eaed !important;
    }
    
    /* Target all nested divs in the bottom bar */
    [data-testid="stBottom"] > div,
    [data-testid="stBottom"] > div > div,
    [data-testid="stBottom"] div {
        max-width: 100% !important;
        box-sizing: border-box !important;
        background-color: transparent !important;
        background: transparent !important;
    }
    
    /* Specifically target the chat input container background */
    [data-testid="stBottom"] [data-testid="stChatInput"],
    [data-testid="stBottom"] [data-testid="stChatInput"] > div {
        background-color: transparent !important;
        background: transparent !important;
    }
    
    /* Force all child elements to respect container width */
    * {
        max-width: 100%;
        box-sizing: border-box;
    }
    
    /* Ensure columns don't overflow */
    [data-testid="column"] {
        min-width: 0 !important;
        overflow: hidden !important;
    }
    
    /* Make buttons wrap text on smaller screens */
    .stButton button {
        white-space: normal !important;
        word-wrap: break-word !important;
        height: auto !important;
        min-height: 2.5rem !important;
    }
    
    /* Responsive adjustments for smaller screens */
    @media (max-width: 1200px) {
        .main .block-container {
            padding-left: 4rem !important;
            padding-right: 4rem !important;
        }
        
        [data-testid="stBottom"] {
            padding-left: 4rem !important;
            padding-right: 4rem !important;
        }
    }
    
    @media (max-width: 768px) {
        [data-testid="stChatMessage"] {
            max-width: 85% !important;
            padding: 0.75rem 1rem !important;
        }
        
        .main .block-container {
            padding-left: 2rem !important;
            padding-right: 2rem !important;
            padding-top: 1.5rem !important;
            padding-bottom: 1.5rem !important;
        }
        
        [data-testid="stBottom"] {
            padding-left: 2rem !important;
            padding-right: 2rem !important;
        }
    }
    
    @media (max-width: 480px) {
        [data-testid="stChatMessage"] {
            max-width: 90% !important;
            padding: 0.5rem 0.75rem !important;
        }
        
        .main .block-container {
            padding-left: 1rem !important;
            padding-right: 1rem !important;
            padding-top: 1rem !important;
            padding-bottom: 1rem !important;
        }
        
        [data-testid="stBottom"] {
            padding-left: 1rem !important;
            padding-right: 1rem !important;
        }
        
        [data-testid="column"] {
            padding-left: 0.25rem !important;
            padding-right: 0.25rem !important;
        }
    }
    
    /* Message content spacing */
    [data-testid="stChatMessage"] p {
        margin-bottom: 0.5rem !important;
        line-height: 1.5 !important;
    }
    
    /* Last message paragraph - remove bottom margin */
    [data-testid="stChatMessage"] p:last-child {
        margin-bottom: 0 !important;
    }
    
    /* Fallback using JavaScript-added classes */
    [data-testid="stChatMessage"].user-msg {
        background-color: #d0e8f5 !important;
        margin-left: auto !important;
        margin-right: 0 !important;
        border-bottom-right-radius: 4px !important;
        border: 1px solid #b8dced !important;
    }
    
    [data-testid="stChatMessage"].user-msg p,
    [data-testid="stChatMessage"].user-msg span,
    [data-testid="stChatMessage"].user-msg div {
        color: #1f4e78 !important;
    }
    
    [data-testid="stChatMessage"].assistant-msg {
        background-color: #f8f9fa !important;
        margin-left: 0 !important;
        margin-right: auto !important;
        border: 1px solid #e9ecef !important;
        border-bottom-left-radius: 4px !important;
    }
    
    [data-testid="stChatMessage"].assistant-msg p,
    [data-testid="stChatMessage"].assistant-msg span,
    [data-testid="stChatMessage"].assistant-msg div {
        color: #333333 !important;
    }
</style>

<script>
    // Style chat messages with classes
    function applyChatStyles() {
        const messages = document.querySelectorAll('[data-testid="stChatMessage"]');
        messages.forEach((msg, index) => {
            // Skip if already styled
            if (msg.classList.contains('user-msg') || msg.classList.contains('assistant-msg')) {
                return;
            }
            
            // Check for avatar indicators
            const hasUserAvatar = msg.querySelector('[data-testid="chatAvatarIcon-user"]') ||
                                 msg.querySelector('img[alt*="user"]') ||
                                 msg.querySelector('[class*="user"]');
            const hasAssistantAvatar = msg.querySelector('[data-testid="chatAvatarIcon-assistant"]') ||
                                      msg.querySelector('img[alt*="assistant"]') ||
                                      msg.querySelector('[class*="assistant"]');
            
            if (hasUserAvatar) {
                msg.classList.add('user-msg');
            } else if (hasAssistantAvatar) {
                msg.classList.add('assistant-msg');
            } else {
                // Fallback: alternate between user and assistant
                // User messages are typically at odd indices (0, 2, 4...)
                if (index % 2 === 0) {
                    msg.classList.add('user-msg');
                } else {
                    msg.classList.add('assistant-msg');
                }
            }
        });
    }
    
    // Apply styles on load and when content changes
    applyChatStyles();
    
    // Watch for new messages
    const observer = new MutationObserver(() => {
        applyChatStyles();
    });
    
    observer.observe(document.body, {
        childList: true,
        subtree: true
    });
</script>
""", unsafe_allow_html=True)

# Sidebar with logo
with st.sidebar:
    # Demo logo - Centered
    col1, col2, col3 = st.columns([0.1, 1, 0.1])
    with col2:
        st.image("logo.png")
    st.markdown("<div style='margin-bottom: 30px;'></div>", unsafe_allow_html=True)
    
    st.markdown("<h3 style='color: #1f4e78; font-size: 20px; font-weight: 600; margin-bottom: 15px;'>Navigation</h3>", unsafe_allow_html=True)
    
    # Create custom styled navigation buttons
    tab1_selected = st.button("📊 Customer Segment Analysis", key="tab1", use_container_width=True)
    tab2_selected = st.button("📋 Customer Analysis and Upsell Opportunities", key="tab2", use_container_width=True)
    tab3_selected = st.button("🧞 Data Assistant", key="tab3", use_container_width=True)
    
    # Store selection in session state
    if "current_tab" not in st.session_state:
        st.session_state.current_tab = "Customer Segment Analysis"
    
    if tab1_selected:
        st.session_state.current_tab = "Customer Segment Analysis"
    elif tab2_selected:
        st.session_state.current_tab = "Customer Analysis and Upsell Opportunities"
    elif tab3_selected:
        st.session_state.current_tab = "Data Assistant"
    
    tab = st.session_state.current_tab
    
    st.markdown("---")
    
    # Powered by Databricks - Centered
    st.markdown("""
    <div style="text-align: center; padding: 10px 0 10px 0;">
        <div style="font-size: 15px; color: #333; margin-bottom: 12px; font-weight: 600;">Powered by</div>
    </div>
    """, unsafe_allow_html=True)
    
    # Center the Databricks logo
    col1, col2, col3 = st.columns([0.5, 2, 0.5])
    with col2:
        st.image("logo.png", width=180)
    
    st.markdown("""
    <div style="text-align: center;">
        <div style="font-size: 13px; color: #333; margin-top: 8px; font-weight: 500;">The Data & AI Company</div>
    </div>
    """, unsafe_allow_html=True)
    
    st.markdown("---")
    
    # User info at bottom
    st.markdown(f"""
    <div style="font-size: 15px; color: #333; line-height: 1.8; font-weight: 500;">
        <strong style="color: #1f4e78;">Logged in as:</strong><br>
        {current_user}
    </div>
    """, unsafe_allow_html=True)

# ================================ Customer Segment Analysis ================================
if tab == "Customer Segment Analysis":
    st.header("📊 Customer Segment Analysis")
    
    # Embed the Databricks Dashboard using basic embedding (iframe)
    dashboard_id = os.getenv("DATABRICKS_DASHBOARD_ID", "")
    workspace_id = os.getenv("DATABRICKS_WORKSPACE_ID", "")
    databricks_host = os.getenv("DATABRICKS_HOST", "")
    
    # Construct the embed URL (using /embed/ path for basic embedding)
    embed_url = f"{databricks_host}/embed/dashboardsv3/{dashboard_id}?o={workspace_id}"
    
    # Display embedded dashboard using iframe
    # Note: Users will be prompted to sign in if they don't have an active Databricks session
    st.markdown(f"""
    <iframe
        src="{embed_url}"
        width="100%"
        height="1200"
        frameborder="0"
        style="border: 1px solid #ddd; border-radius: 8px;"
    ></iframe>
    """, unsafe_allow_html=True)
    
    st.info("💡 **Note:** If you see a sign-in prompt, please authenticate with your Databricks credentials to view the dashboard.")
    
    # Generate sample prospect data for use in other tabs
    import numpy as np
    
    if "top_5_prospects" not in st.session_state:
        np.random.seed(42)
        
        # Generate top prospects data
        def generate_fake_name():
            first_names = ["John", "Sarah", "Michael", "Emily", "David"]
            last_names = ["Smith", "Johnson", "Williams", "Brown", "Jones"]
            return f"{np.random.choice(first_names)} {np.random.choice(last_names)}"
        
        # Create sample data
        prospects_data = {
            'customer_name': [generate_fake_name() for _ in range(5)],
            'age': np.random.randint(35, 70, size=5),
            'income': np.random.randint(150000, 500000, size=5),
            'portfolio_value': np.random.randint(2000000, 10000000, size=5),
            'recommended_product': np.random.choice(
                ["Whole Life Insurance", "Universal Life Insurance", "Variable Life Insurance", 
                 "Premium Riders", "Private Equity Fund"], size=5
            ),
            'opportunity_type': np.random.choice(["Upsell", "Cross-Sell"], size=5),
            'potential_commission': np.random.randint(50000, 200000, size=5),
            'sales_priority': ["High Priority"] * 5,
            'gender': np.random.choice(["Male", "Female"], size=5),
            'marital_status': np.random.choice(["Single", "Married", "Divorced"], size=5),
            'dependents': np.random.randint(0, 4, size=5),
            'acxiom_life_event': np.random.choice(["New Dependant", "None", "Health Risk Update"], size=5)
        }
        
        st.session_state.top_5_prospects = pd.DataFrame(prospects_data)

elif tab == "Customer Analysis and Upsell Opportunities":
    import numpy as np
    
    st.header("Life Insurance Hyperpersonalization")

    # Display high priority prospects table at the top
    st.markdown("### 🎯 High Priority Prospects")
    
    if "top_5_prospects" in st.session_state and not st.session_state.top_5_prospects.empty:
        # Create a display version of the high priority prospects
        display_prospects = st.session_state.top_5_prospects.copy()
        
        # Format the data for display
        display_table = display_prospects[['customer_name', 'age', 'income', 'portfolio_value', 'recommended_product', 'opportunity_type', 'potential_commission', 'sales_priority', 'acxiom_life_event']].copy()
        display_table['income'] = display_table['income'].apply(lambda x: f"${x:,.0f}")
        display_table['portfolio_value'] = display_table['portfolio_value'].apply(lambda x: f"${x:,.0f}")
        display_table['potential_commission'] = display_table['potential_commission'].apply(lambda x: f"${x:,.0f}")
        
        # Rename columns for display
        display_table.columns = ['Customer Name', 'Age', 'Income', 'Portfolio Value', 'Recommended Product', 'Opportunity Type', 'Est. Commission', 'Priority', 'Acxiom Life Event Detected']
        
        # Display as HTML table for guaranteed light theme
        st.markdown(display_table.to_html(index=False, escape=False), unsafe_allow_html=True)
        st.markdown("*These are your top 5 high-priority prospects for insurance upsell opportunities.*")
    else:
        st.info("📋 High priority prospects will appear here after visiting the Customer Segment Analysis tab.")
    
    st.markdown("---")
    st.subheader("🧬 Call Transcripts with NER")
    
    # Generate call transcript records based on top 5 prospects from first tab
    def generate_call_transcript_records():
        # Default records if no top prospects available yet
        if "top_5_prospects" not in st.session_state:
            return [
                {"name":"Alice Johnson","age":63,"gender":"female","issues":[("diabetes","orange"),("high cholesterol","lightpink"),("blurred vision","lightblue"),("numbness in feet","lightgray")],
                 "summary":["Diabetes diagnosis noted","Vision issues reported","Neuropathy symptoms present","Monitor cholesterol levels"]},
                {"name":"Bob Smith","age":72,"gender":"male","issues":[("chest pain","red"),("hypertension","orange"),("shortness of breath","lightcoral"),("atrial fibrillation","pink")],
                 "summary":["Cardiovascular symptoms noted","Potential arrhythmia","Requires cardiac evaluation"]},
                {"name":"Catherine Lin","age":54,"gender":"female","issues":[("severe joint pain","orange"),("difficulty walking","gold"),("history of rheumatoid arthritis","lightgreen"),("chronic fatigue","gray")],
                 "summary":["Arthritis symptoms reported","Chronic mobility issues","May require rheumatology follow-up"]},
                {"name":"David Martinez","age":49,"gender":"male","issues":[("persistent cough","orange"),("exposure to asbestos","lightgray"),("shortness of breath","red"),("chronic bronchitis","brown")],
                 "summary":["Possible occupational lung disease","Chronic bronchitis present","Respiratory follow-up recommended"]},
                {"name":"Elena Petrova","age":67,"gender":"female","issues":[("memory loss","pink"),("confusion","orange"),("family history of Alzheimer's","lightblue"),("difficulty with daily tasks","lightgray")],
                 "summary":["Signs of cognitive decline","Memory issues reported","Neurological assessment suggested"]},
            ]
        
        # Use actual top 5 prospects data
        top_5 = st.session_state.top_5_prospects
        records = []
        
        # Health conditions based on age groups for realistic call transcripts
        health_conditions_by_age = {
            "young": [("anxiety","lightblue"), ("sports injury","lightgreen"), ("allergies","lightyellow")],
            "middle": [("high blood pressure","orange"), ("diabetes","red"), ("back pain","lightgray"), ("stress","lightpink")],
            "older": [("arthritis","orange"), ("heart condition","red"), ("memory concerns","pink"), ("vision problems","lightblue")]
        }
        
        summaries_by_age = {
            "young": ["Mentioned stress from work", "Active lifestyle noted", "No major health concerns"],
            "middle": ["Discussed family health history", "Mentioned recent health screening", "Expressed interest in preventive care"],
            "older": ["Discussed retirement planning", "Mentioned health concerns", "Interested in comprehensive coverage"]
        }
        
        for idx, row in top_5.iterrows():
            age = int(row['age'])
            name = row['customer_name']
            gender = row['gender'].lower()
            
            # Assign health conditions based on age
            if age < 35:
                conditions = health_conditions_by_age["young"]
                summary = summaries_by_age["young"]
            elif age < 55:
                conditions = health_conditions_by_age["middle"] 
                summary = summaries_by_age["middle"]
            else:
                conditions = health_conditions_by_age["older"]
                summary = summaries_by_age["older"]
            
            records.append({
                "name": name,
                "age": age,
                "gender": gender,
                "issues": conditions,
                "summary": summary
            })
        
        return records
    
    fake_records = generate_call_transcript_records()
    names = [f"{r['name']} (Age {r['age']})" for r in fake_records]
    selected = st.selectbox("Select a customer", options=names)
    record = fake_records[names.index(selected)]

    st.markdown("#### Call Transcript with Condition Details")
    highlighted = ", ".join([f"<span style='background-color:{c}'>{t}</span>" for t,c in record["issues"]])
    st.markdown(f"Patient is a {record['age']}-year-old {record['gender']} with a history of {highlighted}.", unsafe_allow_html=True)

    st.markdown("#### AI Summary of Risky Phrases")
    for b in record["summary"]:
        st.markdown(f"- {b}")

    if "export_table" not in st.session_state:
        st.session_state.export_table = pd.DataFrame()
    if "review_queue" not in st.session_state:
        st.session_state.review_queue = pd.DataFrame()

    st.markdown("### Action")

    # Use data from selected customer record
    selected_customer_name = record['name']
    
    # Find matching prospect data if available
    prospect_data = None
    if "top_5_prospects" in st.session_state:
        matching_prospects = st.session_state.top_5_prospects[
            st.session_state.top_5_prospects['customer_name'] == selected_customer_name
        ]
        if not matching_prospects.empty:
            prospect_data = matching_prospects.iloc[0]
    
    if prospect_data is not None:
        current_record = {
            "name": prospect_data['customer_name'],
            "age": int(prospect_data['age']),
            "sex": "M" if prospect_data['gender'] == 'Male' else "F" if prospect_data['gender'] == 'Female' else "O",
            "BMI": round(np.random.uniform(20, 35), 1),  # Generate realistic BMI
            "marital_status": prospect_data['marital_status'],
            "children": int(prospect_data['dependents']),
            "medical_history": ", ".join([issue[0] for issue in record['issues']])
        }
    else:
        # Fallback to default record
        current_record = {
            "name": selected_customer_name, "age": record['age'], "sex": "M" if record['gender'] == 'male' else "F",
            "BMI": round(np.random.uniform(20, 35), 1), "marital_status": "Unknown", "children": 0,
            "medical_history": ", ".join([issue[0] for issue in record['issues']])
        }
    current_df = pd.DataFrame([current_record])

    # Single action button
    if st.button("✅ Add to Salesforce Export", key="add_to_salesforce", type="primary"):
        st.session_state.export_table = pd.concat([st.session_state.export_table, current_df], ignore_index=True)
        st.success("Lead added to Salesforce export table!")

    # Salesforce Export Table - directly below the action button
    st.markdown("---")
    st.markdown("#### 📋 Salesforce Export Table")
    if not st.session_state.export_table.empty:
        st.markdown(st.session_state.export_table.to_html(index=False, escape=False), unsafe_allow_html=True)
    else:
        st.info("No leads added yet. Use the button above to add leads to export.")

    if not st.session_state.export_table.empty:
        csv_buffer = io.StringIO()
        st.session_state.export_table.to_csv(csv_buffer, index=False)
        st.download_button(
            label="📤 Export to Salesforce (CSV)",
            data=csv_buffer.getvalue(),
            file_name="salesforce_export.csv",
            mime="text/csv",
            key="export_csv",
            type="primary"
        )

# ============================ Data Assistant ===============================
elif tab == "Data Assistant":
    databricks_host = os.getenv("DATABRICKS_HOST", "")

    import json
    import pandas as pd
    import streamlit as st
    from genie_embedding import (
        get_genie_space_id,
        new_genie_conversation,
        continue_genie_conversation,
    )

    st.header("🧞 Data Assistant (Genie Space)")
    
    # Welcome message
    st.markdown("""
        <p style='text-align: center; color: #6c757d; font-size: 1.05rem; margin: 1rem 0 2rem 0;'>
            <strong>Ask me anything</strong> about your data! 🔍 I can analyze trends, generate insights, and answer questions in natural language. ✨
        </p>
    """, unsafe_allow_html=True)

    # --- Session state ---
    if "genie_conversation_id" not in st.session_state:
        st.session_state.genie_conversation_id = None
    if "genie_message_id" not in st.session_state:
        st.session_state.genie_message_id = None
    if "genie_history" not in st.session_state:
        st.session_state.genie_history = []

    # --- Quick prompts ---
    st.caption("💡 Try a quick prompt:")
    
    # Use a container with max-width for responsive layout
    demo_prompts = [
        "What is the average income of customers by occupation?",
        "Which product type has the highest total coverage amount?",
        "List the top 5 customers with the most policies.",
        "How many transactions had a payment status of 'Missed' in 2025?",
    ]
    
    # Create responsive columns - stack on small screens
    cols = st.columns([1, 1, 1, 1])
    for i, (c, p) in enumerate(zip(cols, demo_prompts)):
        with c:
            if st.button(p, key=f"genie_demo_{i}", use_container_width=True):
                st.session_state["pending_question"] = p
                st.rerun()

    # Reset button
    if st.button("🔄 Reset conversation", key="genie_reset"):
        st.session_state.genie_conversation_id = None
        st.session_state.genie_message_id = None
        st.session_state.genie_history = []
        st.rerun()

    # --- Display chat history ---
    for msg in st.session_state.genie_history:
        if msg["role"] == "user":
            # User message - custom styled light blue bubble
            st.markdown(f"""
                <div style="display: flex; justify-content: flex-end; margin-bottom: 1.5rem; width: 100%; max-width: 100%; box-sizing: border-box; overflow: hidden;">
                    <div style="background-color: #d0e8f5; color: #1f4e78; padding: 1rem 1.5rem; 
                                border-radius: 18px; border-bottom-right-radius: 4px; 
                                max-width: 75%; border: 1px solid #b8dced; 
                                box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
                                word-wrap: break-word; overflow-wrap: break-word; box-sizing: border-box;">
                        {msg["content"]}
                    </div>
                </div>
            """, unsafe_allow_html=True)
        else:
            # Assistant message - custom styled gray bubble
            st.markdown(f"""
                <div style="display: flex; justify-content: flex-start; margin-bottom: 1.5rem; width: 100%; max-width: 100%; box-sizing: border-box; overflow: hidden;">
                    <div style="background-color: #f8f9fa; color: #333333; padding: 1rem 1.5rem; 
                                border-radius: 18px; border-bottom-left-radius: 4px; 
                                max-width: 75%; border: 1px solid #e9ecef; 
                                box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
                                word-wrap: break-word; overflow-wrap: break-word; box-sizing: border-box;">
            """, unsafe_allow_html=True)
            
            # Check if this is a dataframe response
            if msg.get("type") == "dataframe" and "dataframe" in msg:
                st.markdown(msg["content"])
                st.dataframe(msg["dataframe"], use_container_width=True)
            else:
                st.markdown(msg["content"])
            
            st.markdown("</div></div>", unsafe_allow_html=True)

    # --- Handle pending question from demo buttons ---
    if "pending_question" in st.session_state:
        user_q = st.session_state.pending_question
        del st.session_state.pending_question
    else:
        user_q = None

    # --- Chat input ---
    prompt = st.chat_input("Ask a question about your data...")
    if prompt:
        user_q = prompt

    # --- Process question ---
    if user_q:
        # Display user message immediately
        with st.chat_message("user"):
            st.markdown(user_q)
        st.session_state.genie_history.append({"role": "user", "content": user_q})

        # Show assistant response
        with st.chat_message("assistant"):
            try:
                with st.spinner("Thinking..."):
                    # Resolve space ID and call Genie
                    space_id = get_genie_space_id(app="agent")

                    # Start or continue conversation
                    if st.session_state.genie_conversation_id is None:
                        result = new_genie_conversation(space_id, user_q, databricks_host)
                        st.session_state.genie_conversation_id = result.get(
                            "conversation_id", st.session_state.genie_conversation_id
                        )
                        st.session_state.genie_message_id = result.get(
                            "message_id", st.session_state.genie_message_id
                        )
                    else:
                        result = continue_genie_conversation(
                            space_id,
                            user_q,
                            st.session_state.genie_conversation_id,
                            databricks_host
                        )
                        st.session_state.genie_message_id = result.get(
                            "message_id", st.session_state.genie_message_id
                        )

                # Detect response type and render appropriately
                # Check for table/query results first (rows + columns)
                if "query_result" in result and result["query_result"]:
                    try:
                        # Parse JSON query results
                        rows = json.loads(result["query_result"])
                        
                        # Verify it's actually table data (list of dicts with rows/columns)
                        if isinstance(rows, list) and len(rows) > 0:
                            df = pd.DataFrame(rows)
                            
                            # Display table with header
                            st.markdown("**Query results:**")
                            st.dataframe(df, use_container_width=True)
                            
                            # Store dataframe in history for persistence
                            st.session_state.genie_history.append({
                                "role": "assistant",
                                "content": "**Query results:**",
                                "type": "dataframe",
                                "dataframe": df
                            })
                        else:
                            # Empty result set
                            st.info("Query returned no results.")
                            st.session_state.genie_history.append({
                                "role": "assistant",
                                "content": "Query returned no results.",
                                "type": "text"
                            })
                    except json.JSONDecodeError as e:
                        error_msg = f"⚠️ Could not parse query results as JSON: {str(e)}"
                        st.error(error_msg)
                        st.session_state.genie_history.append({
                            "role": "assistant",
                            "content": error_msg,
                            "type": "error"
                        })
                    except Exception as e:
                        error_msg = f"⚠️ Error rendering table: {str(e)}"
                        st.error(error_msg)
                        st.session_state.genie_history.append({
                            "role": "assistant",
                            "content": error_msg,
                            "type": "error"
                        })
                
                # Check for text/markdown response
                elif "content" in result and result["content"]:
                    # Stream text response character-by-character
                    def stream_text():
                        for char in result["content"]:
                            yield char
                    
                    response_text = st.write_stream(stream_text())
                    st.session_state.genie_history.append({
                        "role": "assistant",
                        "content": response_text,
                        "type": "text"
                    })
                
                # No recognizable content
                else:
                    warning_msg = "No content returned from Genie."
                    st.warning(warning_msg)
                    st.session_state.genie_history.append({
                        "role": "assistant",
                        "content": warning_msg,
                        "type": "text"
                    })

            except Exception as e:
                error_msg = f"❌ Genie error: {str(e)}"
                st.error(error_msg)
                st.session_state.genie_history.append({
                    "role": "assistant",
                    "content": error_msg,
                    "type": "error"
                })
        
        st.rerun()
