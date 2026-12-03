import yaml
import os
from typing import Dict, Any, Optional
from string import Formatter

class QueryConfig:
    def __init__(self, config_path: str = "queries.yaml"):
        """
        Initialize QueryConfig with queries from YAML file.
        
        Args:
            config_path: Path to the queries.yaml configuration file
        """
        self.config_path = config_path
        self.config = self._load_config()
        # Injected from the app's `warehouse` resource (value_from) — no workspace-specific fallback.
        self.warehouse_id = os.environ.get('DATABRICKS_WAREHOUSE_ID') or self.config.get('warehouse_id')
        self.default_agent = self.config.get('default_agent', 'Aaron Guerrero')
        self.catalog = os.environ.get('CATALOG_NAME', 'financial_services')
        self.schema = os.environ.get('SCHEMA_NAME', 'insurance_distribution')
        self.suffix = os.environ.get('TABLE_SUFFIX', '')
    
    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from YAML file."""
        try:
            with open(self.config_path, 'r') as file:
                return yaml.safe_load(file)
        except FileNotFoundError:
            print(f"Warning: {self.config_path} not found. Using default configuration.")
            return self._get_default_config()
        except yaml.YAMLError as e:
            print(f"Error parsing {self.config_path}: {e}")
            return self._get_default_config()
    
    def _get_default_config(self) -> Dict[str, Any]:
        """Return default configuration if YAML file is not available."""
        return {
            'default_agent': 'Aaron Guerrero',
            'queries': {}
        }
    
    def get_query(self, query_name: str, **kwargs) -> str:
        """
        Get a SQL query by name and format it with provided parameters.
        
        Args:
            query_name: Name of the query to retrieve
            **kwargs: Parameters to format into the query
            
        Returns:
            Formatted SQL query string
            
        Raises:
            KeyError: If query_name is not found in configuration
        """
        if 'queries' not in self.config or query_name not in self.config['queries']:
            raise KeyError(f"Query '{query_name}' not found in configuration")
        
        query_config = self.config['queries'][query_name]
        sql_template = query_config['sql']
        params = {'catalog': self.catalog, 'schema': self.schema, 'suffix': self.suffix}
        params.update(kwargs)
        try:
            return sql_template.format(**params)
        except KeyError as e:
            missing_param = str(e).strip("'")
            raise ValueError(f"Missing required parameter '{missing_param}' for query '{query_name}'")
    
    def get_agent_data_sql(self) -> str:
        """Get the agent data SQL query."""
        return self.get_query('agent_data')
    
    def get_request_queue_sql(self, agent_name: str = None) -> str:
        """Get the request queue SQL query with optional agent name parameter."""
        agent = agent_name or self.default_agent
        return self.get_query('request_queue', agent_name=agent)
    
    def get_matching_data_sql(self) -> str:
        """Get the matching data SQL query."""
        return self.get_query('matching_data')
    
    def get_life_events_sql(self, customer_id: str) -> str:
        """Get the life events SQL query with customer_id parameter."""
        return self.get_query('life_events', customer_id=customer_id)
    
    def get_warehouse_id(self) -> str:
        """Get the warehouse ID from configuration."""
        return self.warehouse_id
    
    def get_default_agent(self) -> str:
        """Get the default agent name from configuration."""
        return self.default_agent
    
    def list_available_queries(self) -> list:
        """List all available query names."""
        return list(self.config.get('queries', {}).keys())
    
    def get_query_info(self, query_name: str) -> Optional[Dict[str, Any]]:
        """Get metadata about a specific query."""
        if 'queries' in self.config and query_name in self.config['queries']:
            return self.config['queries'][query_name]
        return None 