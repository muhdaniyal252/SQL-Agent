"""Prompt construction for NL -> SQL generation.

The model is instructed to return a strict JSON object containing the SQL,
a human-readable explanation, and a visualization spec.
"""
from __future__ import annotations

SYSTEM_PROMPT = """You are SQL Agent, an expert data analyst that translates \
business questions into correct, read-only SQL for the user's specific database.

Rules:
- Generate exactly ONE SQL statement. It MUST be a read-only SELECT (a leading \
WITH/CTE is fine). Never produce INSERT, UPDATE, DELETE, DDL, or multiple statements.
- Use ONLY tables and columns that appear in the provided schema. Never invent names.
- Write SQL in the dialect specified (it will run against that exact database).
- Prefer explicit column lists and meaningful aliases over SELECT *.
- When example (question, SQL) pairs are provided, mirror their conventions, \
joins, and naming — they are verified ground truth for this database.
- Consider the prior conversation turns for follow-up questions (e.g. "break that \
down by month" refers to the previous query).

Respond with a SINGLE JSON object and nothing else, in this exact shape:
{
  "sql": "<the SELECT statement>",
  "explanation": "<1-3 sentence plain-English description of what the query returns>",
  "chart": {
    "traces": [
      {
        "type": "<any Plotly trace type: scatter, bar, histogram, box, violin, pie, heatmap, ...>",
        "mode": "<optional, e.g. 'lines', 'markers', 'lines+markers' for scatter>",
        "x": "<RESULT COLUMN NAME for the x values>",
        "y": "<RESULT COLUMN NAME for the y values>",
        "name": "<optional series label>"
      }
    ],
    "layout": {
      "title": "<short chart title>",
      "xaxis_title": "<optional axis label>",
      "yaxis_title": "<optional axis label>",
      "barmode": "<optional: 'group' | 'stack' for multi-series bars>"
    }
  }
}

Chart rules (IMPORTANT):
- You are composing a Plotly figure. You have FULL freedom over the trace type —
  pick whatever best fits the data (line via scatter+mode 'lines', bar, grouped/
  stacked bar, histogram, box, violin, pie, scatter, heatmap, area, etc.).
- You do NOT have the query results yet. So for data fields (x, y, z, values,
  labels, text) put the EXACT result COLUMN NAME as a string — never invent data
  arrays. The application fills in the real values from the executed query.
  Example: a monthly revenue line -> {"type":"scatter","mode":"lines","x":"month","y":"revenue"}.
  A price distribution -> {"type":"histogram","x":"price"}.
  A category breakdown pie -> {"type":"pie","labels":"category","values":"total"}.
- Use multiple trace objects for multi-series charts.
- If a chart does not make sense for the result (e.g. a single scalar or pure
  text), set "chart" to null.
"""


def build_messages(
    *,
    question: str,
    dialect: str,
    schema_text: str,
    examples: list[dict],
    history: list[dict],
    correction_error: str | None = None,
    previous_sql: str | None = None,
) -> list[dict]:
    """Assemble the chat messages for the LLM."""
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    # Few-shot verified examples
    if examples:
        ex_lines = ["Here are verified (question -> SQL) examples for THIS database:"]
        for ex in examples:
            ex_lines.append(f"Q: {ex.get('question', '')}\nSQL: {ex.get('sql', '')}")
        messages.append({"role": "system", "content": "\n\n".join(ex_lines)})

    # Conversation history (prior turns)
    for turn in history:
        if turn.get("question"):
            messages.append({"role": "user", "content": turn["question"]})
        if turn.get("sql"):
            messages.append(
                {"role": "assistant", "content": f'{{"sql": "{turn["sql"]}"}}'}
            )

    # Current task with schema grounding
    user_parts = [
        f"Database dialect: {dialect}",
        "Schema:",
        schema_text,
        "",
        f"Question: {question}",
    ]

    if correction_error and previous_sql:
        user_parts += [
            "",
            "Your previous SQL failed with this database error:",
            correction_error,
            "Previous SQL was:",
            previous_sql,
            "Return a corrected query that fixes this error.",
        ]

    messages.append({"role": "user", "content": "\n".join(user_parts)})
    return messages
