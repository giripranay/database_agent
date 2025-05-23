# Required: pip install openai flask sqlalchemy pandas

import os
import openai
import sqlite3
import pandas as pd
from flask import Flask, request, jsonify

openai.api_key = os.getenv("OPENAI_API_KEY")

db_path = 'example.db'  # SQLite DB for testing

def execute_sql(sql):
    try:
        conn = sqlite3.connect(db_path)
        df = pd.read_sql_query(sql, conn)
        conn.close()
        return df.to_dict(orient="records")
    except Exception as e:
        return {"error": str(e)}

# 1. NLU Module using GPT

def nlu_module(natural_language_input):
    prompt = f"""
    You are an assistant that extracts database query intent from natural language.
    Input: "{natural_language_input}"
    Output format: JSON with keys: intent, table, columns, filters (if any)
    """
    response = openai.ChatCompletion.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}]
    )
    structured = response.choices[0].message['content']
    return eval(structured)  # Consider replacing eval with json.loads if response is valid JSON

# 2. Query Generation Module

def generate_sql(structured_intent):
    intent = structured_intent["intent"].lower()
    table = structured_intent["table"]
    columns = ", ".join(structured_intent.get("columns", ["*"]))
    filters = structured_intent.get("filters", {})

    where_clauses = []
    for col, cond in filters.items():
        op = cond["operator"]
        val = cond["value"]
        if isinstance(val, list):
            val = f"'{val[0]}' AND '{val[1]}'"
            clause = f"{col} {op} {val}"
        else:
            clause = f"{col} {op} '{val}'"
        where_clauses.append(clause)

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    if intent == "select":
        return f"SELECT {columns} FROM {table}{where_sql};"
    else:
        return "-- Unsupported intent"

# 3. Response Generation Module

def generate_response(summary, raw_json):
    return {
        "summary": summary,
        "response": raw_json
    }

# Flask app for demonstration
app = Flask(__name__)

@app.route("/query", methods=["POST"])
def handle_query():
    input_text = request.json.get("query")

    try:
        structured = nlu_module(input_text)
        
        # sql = generate_sql(structured)
        # result = execute_sql(sql)

        # if isinstance(result, dict) and "error" in result:
        #     return jsonify(generate_response("Error executing query.", result)), 400

        # summary_prompt = f"Summarize this result in one sentence: {result}"
        # summary_resp = openai.ChatCompletion.create(
        #     model="gpt-4",
        #     messages=[{"role": "user", "content": summary_prompt}]
        # )
        # summary = summary_resp.choices[0].message['content']

        return jsonify(generate_response(summary, result))
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(debug=True)
