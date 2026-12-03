#!/bin/bash

# Deploy the Ironshore Portfolio Monitor App to Databricks.
# Usage: ./deploy.sh [--verbose] [--create]

set -e

# Always run from this script's directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Parse command line arguments
VERBOSE=false
CREATE_APP=false
for arg in "$@"; do
  case $arg in
    --verbose)
      VERBOSE=true
      echo "Verbose mode enabled"
      ;;
    --create)
      CREATE_APP=true
      echo "App creation mode enabled"
      ;;
    *)
      echo "Unknown argument: $arg"
      echo "Usage: ./deploy.sh [--verbose] [--create]"
      exit 1
      ;;
  esac
done

print_timing() {
  if [ "$VERBOSE" = true ]; then
    echo "$(date '+%H:%M:%S') - $1"
  fi
}

# Load environment variables
print_timing "Loading environment variables"
if [ -f .env.local ]; then
  set -a
  source .env.local
  set +a
fi

# Save our custom vars before cleaning env (Databricks CLI misinterprets them)
_APP_NAME="$DATABRICKS_APP_NAME"
_AUTH_TYPE="$DATABRICKS_AUTH_TYPE"
_PROFILE="$DATABRICKS_CONFIG_PROFILE"
_SOURCE_PATH="$DBA_SOURCE_CODE_PATH"
_HOST="$DATABRICKS_HOST"
_TOKEN="$DATABRICKS_TOKEN"

# Unset all env vars that conflict with Databricks CLI
unset DATABRICKS_AUTH_TYPE DATABRICKS_CONFIG_PROFILE DATABRICKS_HOST DATABRICKS_TOKEN

# Validate required configuration
if [ -z "$_SOURCE_PATH" ]; then
  echo "DBA_SOURCE_CODE_PATH is not set. Add it to .env.local"
  exit 1
fi

if [ -z "$_APP_NAME" ]; then
  echo "DATABRICKS_APP_NAME is not set. Add it to .env.local"
  exit 1
fi

if [ -z "$_AUTH_TYPE" ]; then
  echo "DATABRICKS_AUTH_TYPE is not set. Add it to .env.local"
  exit 1
fi

# Handle authentication
print_timing "Starting authentication"
echo "Authenticating with Databricks..."

if [ "$_AUTH_TYPE" = "pat" ]; then
  if [ -z "$_HOST" ] || [ -z "$_TOKEN" ]; then
    echo "PAT authentication requires DATABRICKS_HOST and DATABRICKS_TOKEN."
    exit 1
  fi
  echo "Using Personal Access Token authentication"
  export DATABRICKS_HOST="$_HOST"
  export DATABRICKS_TOKEN="$_TOKEN"
  AUTH_RESULT=$(databricks current-user me 2>&1) || {
    echo "PAT authentication failed."
    exit 1
  }

elif [ "$_AUTH_TYPE" = "profile" ]; then
  if [ -z "$_PROFILE" ]; then
    echo "Profile authentication requires DATABRICKS_CONFIG_PROFILE."
    exit 1
  fi
  echo "Using profile authentication: $_PROFILE"
  AUTH_RESULT=$(databricks current-user me --profile "$_PROFILE" 2>&1) || {
    echo "Profile authentication failed. Try: databricks auth login --profile $_PROFILE"
    exit 1
  }

else
  echo "Invalid DATABRICKS_AUTH_TYPE: $_AUTH_TYPE. Must be 'pat' or 'profile'."
  exit 1
fi

echo "Databricks authentication successful"
print_timing "Authentication completed"

# Helper for databricks CLI with optional profile
dbcli() {
  if [ "$_AUTH_TYPE" = "profile" ]; then
    databricks "$@" --profile "$_PROFILE"
  else
    databricks "$@"
  fi
}

# Re-export for downstream use
DATABRICKS_APP_NAME="$_APP_NAME"
DBA_SOURCE_CODE_PATH="$_SOURCE_PATH"

# Display app info
display_app_info() {
  echo ""
  echo "App Name: $DATABRICKS_APP_NAME"
  APP_URL=$(dbcli apps get "$DATABRICKS_APP_NAME" --output json 2>/dev/null | python3 -c "
import json, sys
try:
    data = json.load(sys.stdin)
    print(data.get('url', 'URL not available'))
except:
    print('URL not available')
" 2>/dev/null)
  echo "App URL: $APP_URL"
  echo ""
}

display_app_info

# Check if app needs to be created
if [ "$CREATE_APP" = true ]; then
  print_timing "Starting app creation check"
  echo "Checking if app '$DATABRICKS_APP_NAME' exists..."

  APP_EXISTS=$(dbcli apps list 2>/dev/null | grep -c "^$DATABRICKS_APP_NAME " 2>/dev/null || echo "0")
  APP_EXISTS=$(echo "$APP_EXISTS" | head -1 | tr -d '\n')

  if [ "$APP_EXISTS" -eq 0 ]; then
    echo "App '$DATABRICKS_APP_NAME' does not exist. Creating it..."
    if [ "$VERBOSE" = true ]; then
      dbcli apps create "$DATABRICKS_APP_NAME"
    else
      dbcli apps create "$DATABRICKS_APP_NAME" > /dev/null 2>&1
    fi
    echo "App '$DATABRICKS_APP_NAME' created successfully"
  else
    echo "App '$DATABRICKS_APP_NAME' already exists"
  fi
  print_timing "App creation check completed"
fi

# Build frontend
print_timing "Starting frontend build"
echo "Building frontend..."
cd client
if [ "$VERBOSE" = true ]; then
  bun run build
else
  bun run build > /dev/null 2>&1
fi
cd ..
echo "Frontend build complete"
print_timing "Frontend build completed"

# Create workspace directory and sync source
print_timing "Starting workspace setup"
echo "Creating workspace directory..."
dbcli workspace mkdirs "$DBA_SOURCE_CODE_PATH"
echo "Workspace directory created"

echo "Syncing source code to workspace..."
dbcli sync . "$DBA_SOURCE_CODE_PATH"
echo "Source code uploaded"

# Upload built frontend assets (excluded by .gitignore but needed at runtime)
echo "Uploading frontend build artifacts..."
dbcli workspace import-dir client/build "$DBA_SOURCE_CODE_PATH/client/build" --overwrite
echo "Frontend build artifacts uploaded"
print_timing "Workspace setup completed"

# Deploy to Databricks
print_timing "Starting Databricks deployment"
echo "Deploying to Databricks..."

if [ "$VERBOSE" = true ]; then
  dbcli apps deploy "$DATABRICKS_APP_NAME" --source-code-path "$DBA_SOURCE_CODE_PATH" --debug
else
  dbcli apps deploy "$DATABRICKS_APP_NAME" --source-code-path "$DBA_SOURCE_CODE_PATH"
fi
print_timing "Databricks deployment completed"

echo ""
echo "Deployment complete!"
echo ""

# Get app URL
echo "Getting app URL..."
APP_URL=$(dbcli apps list --output json 2>/dev/null | python3 -c "
import json, sys
try:
    data = json.load(sys.stdin)
    if isinstance(data, list):
        apps = data
    else:
        apps = data.get('apps', [])
    for app in apps:
        if app.get('name') == '$DATABRICKS_APP_NAME':
            print(app.get('url', ''))
            break
except: pass
" 2>/dev/null)

if [ -n "$APP_URL" ]; then
  echo "Your app is available at:"
  echo "$APP_URL"
  echo ""
  echo "Monitor deployment logs at:"
  echo "$APP_URL/logz"
else
  echo "Your app should be available at:"
  echo "$DATABRICKS_HOST/apps/$DATABRICKS_APP_NAME"
fi

echo ""
echo "To check the status:"
if [ "$DATABRICKS_AUTH_TYPE" = "profile" ]; then
  echo "databricks apps list --profile $DATABRICKS_CONFIG_PROFILE"
else
  echo "databricks apps list"
fi
echo ""
echo "If the app fails to start, visit the /logz endpoint for installation issues."
