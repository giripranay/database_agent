import os
import openai
import json
from mcp.server.fastmcp import FastMCP
from dotenv import load_dotenv

load_dotenv()  # load environment variables from .env

# Optional: verify it’s loaded
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    raise ValueError("OPENAI_API_KEY is not set in the .env file")


mcp = FastMCP("SQL")



def nlu_module(natural_language_input):
    prompt = f"""
You are an intelligent agent that translates natural language into structured intent for database access.
Return your answer in JSON format. Your JSON must use the following fields **when applicable**:

- intent: Type of request. One of ["select", "insert", "update", "delete", "describe"]
- table: The main table the query is about.
- columns: A list of columns to include (use "*" for all).
- filters: A dictionary of conditions. Each key is a column, and each value includes:
    - operator: SQL operator like '=', '>', '<', 'LIKE', 'BETWEEN', etc.
    - value: A single value or a list (for BETWEEN or IN)
- joins: A list of joins, where each item contains:
    - table: The table to join.
    - on: The ON condition (e.g., "users.id = orders.user_id")
- object: For describe intent, could be "databases", "tables", or a table name.

### Examples:

#### Example 1: Filtered SELECT
Input: "Show all users who signed up in January 2023."
Output:
{{
  "intent": "select",
  "table": "users",
  "columns": ["*"],
  "filters": {{
    "signup_date": {{
      "operator": "BETWEEN",
      "value": ["2023-01-01", "2023-01-31"]
    }}
  }}
}}

#### Example 2: JOIN
Input: "Show user names and the products they bought with category."
Output:
{{
  "intent": "select",
  "table": "users",
  "columns": ["users.name", "products.name", "products.category"],
  "joins": [
    {{
      "table": "orders",
      "on": "users.id = orders.user_id"
    }},
    {{
      "table": "products",
      "on": "orders.product_id = products.id"
    }}
  ]
}}

#### Example 3: Metadata request
Input: "List all available databases"
Output:
{{
  "intent": "describe",
  "object": "databases"
}}

Now convert this input into structured JSON:
\"\"\"{natural_language_input}\"\"\"
"""

    response = openai.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}]
    )
    structured = response.choices[0].message.content.strip()
    print(structured)
    return json.loads(structured)  # Safer than eval


def generate_sql(intent_json):
    intent = intent_json.get("intent")

    if intent == "select":
        table = intent_json.get("table")
        columns = intent_json.get("columns", ["*"])
        joins = intent_json.get("joins", [])
        filters = intent_json.get("filters", {})
        group_by = intent_json.get("group_by", [])
        order_by = intent_json.get("order_by", [])
        limit = intent_json.get("limit")

        # SELECT and FROM
        columns_str = ", ".join(columns)
        query = f"SELECT {columns_str} FROM {table}"

        # JOINs
        for join in joins:
            join_table = join.get("table")
            join_on = join.get("on")
            query += f" JOIN {join_table} ON {join_on}"

        # WHERE clause
        if filters:
            filter_clauses = []
            for column, condition in filters.items():
                operator = condition.get("operator")
                value = condition.get("value")

                if operator.upper() == "BETWEEN" and isinstance(value, list) and len(value) == 2:
                    filter_clauses.append(f"{column} BETWEEN '{value[0]}' AND '{value[1]}'")
                elif operator.upper() in ["=", ">", "<", ">=", "<=", "<>"]:
                    if isinstance(value, str) and not value.isnumeric():
                        value = f"'{value}'"
                    filter_clauses.append(f"{column} {operator} {value}")
                elif operator.upper() == "LIKE":
                    filter_clauses.append(f"{column} LIKE '{value}'")
                else:
                    filter_clauses.append(f"-- Unsupported filter: {column} {operator} {value}")
            
            if filter_clauses:
                query += " WHERE " + " AND ".join(filter_clauses)

        # GROUP BY clause
        if group_by:
            query += " GROUP BY " + ", ".join(group_by)

        # ORDER BY clause
        if order_by:
            query += " ORDER BY " + ", ".join(order_by)

        # LIMIT clause
        if limit:
            query += f" LIMIT {limit}"

        return query + ";"

    elif intent == "describe":
        obj = intent_json.get("object", "")
        if obj.lower() == "databases":
            return "SHOW DATABASES;"
        elif obj.lower() == "tables":
            return "SHOW TABLES;"
        else:
            return f"DESCRIBE {obj};"

    elif intent == "list_databases":
        return "SHOW DATABASES;"

    elif intent == "list_tables":
        return "SHOW TABLES;"

    else:
        return "-- Unsupported intent"


@mcp.tool()
def nlu_to_sql(natural_language_input):
    """ Generates SQL query from natural language.
    
    """
    prompt = f"""
You are an intelligent agent that translates natural language into structured intent for database access.
Return your answer in JSON format. Your JSON must use the following fields **when applicable**:

- intent: Type of request. One of ["select", "insert", "update", "delete", "describe"]
- table: The main table the query is about.
- columns: A list of columns to include (use "*" for all).
- filters: A dictionary of conditions. Each key is a column, and each value includes:
    - operator: SQL operator like '=', '>', '<', 'LIKE', 'BETWEEN', etc.
    - value: A single value or a list (for BETWEEN or IN)
- joins: A list of joins, where each item contains:
    - table: The table to join.
    - on: The ON condition (e.g., "users.id = orders.user_id")
- object: For describe intent, could be "databases", "tables", or a table name.

Convert this input into structured JSON:
\"\"\"{natural_language_input}\"\"\"
"""

    response = openai.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}]
    )

    intent_json = json.loads(response.choices[0].message.content.strip())
    intent = intent_json.get("intent")

    if intent == "select":
        table = intent_json.get("table")
        columns = intent_json.get("columns", ["*"])
        joins = intent_json.get("joins", [])
        filters = intent_json.get("filters", {})
        group_by = intent_json.get("group_by", [])
        order_by = intent_json.get("order_by", [])
        limit = intent_json.get("limit")

        columns_str = ", ".join(columns)
        query = f"SELECT {columns_str} FROM {table}"

        for join in joins:
            join_table = join.get("table")
            join_on = join.get("on")
            query += f" JOIN {join_table} ON {join_on}"

        if filters:
            filter_clauses = []
            for column, condition in filters.items():
                operator = condition.get("operator")
                value = condition.get("value")

                if operator.upper() == "BETWEEN" and isinstance(value, list) and len(value) == 2:
                    filter_clauses.append(f"{column} BETWEEN '{value[0]}' AND '{value[1]}'")
                elif operator.upper() in ["=", ">", "<", ">=", "<=", "<>"]:
                    if isinstance(value, str) and not value.isnumeric():
                        value = f"'{value}'"
                    filter_clauses.append(f"{column} {operator} {value}")
                elif operator.upper() == "LIKE":
                    filter_clauses.append(f"{column} LIKE '{value}'")
                else:
                    filter_clauses.append(f"-- Unsupported filter: {column} {operator} {value}")
            query += " WHERE " + " AND ".join(filter_clauses)

        if group_by:
            query += " GROUP BY " + ", ".join(group_by)

        if order_by:
            query += " ORDER BY " + ", ".join(order_by)

        if limit:
            query += f" LIMIT {limit}"

        return query + ";"

    elif intent == "describe":
        obj = intent_json.get("object", "")
        if obj.lower() == "databases":
            return "SHOW DATABASES;"
        elif obj.lower() == "tables":
            return "SHOW TABLES;"
        else:
            return f"DESCRIBE {obj};"

    else:
        return "-- Unsupported intent or not implemented."

test = [
    "List all employees who joined after January 1st, 2022.",
    "Show all orders placed between March and May 2023.",
    "What is the total revenue generated by each product category?",
    "Get the names of customers and their order dates.",
    "Find products that cost more than $100 and belong to the 'Electronics' category.",
    "Describe the structure of the 'users' table.",
    "What databases are available?",
    "Show employee names and their department names.",
    "How many users signed up in 2024?",
    "I want to add a new user to the database.",
    "What is the happening in usa?"
]

# test_input = test[10]
# structured_output = nlu_module(test_input)

# query = generate_sql(structured_output)

# print(test_input)
# print(query)

# for sentence in test:
#     print(sentence, nlu_to_sql(sentence))


if __name__ == "__main__":
    # Initialize and run the server
    mcp.run(transport='stdio')