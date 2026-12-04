import os
import logging
from flask import Flask, render_template, request, jsonify, session
from google import genai
from google.genai import types
from dotenv import load_dotenv
from markdown import markdown
from markdown.extensions import Extension
from markdown.treeprocessors import Treeprocessor
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

# ------------------------------
# Load environment variables
# ------------------------------
load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise ValueError("❌ Please set GEMINI_API_KEY in your .env file")

# ------------------------------
# Configure Gemini API
# ------------------------------
# Uses the google-genai SDK. The older google-generativeai package is
# deprecated, and the gemini-1.5 models are no longer served.
# Without a timeout the SDK waits forever, which would hang the request
REQUEST_TIMEOUT_MS = 60_000
client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_MS),
)
MODEL_NAME = "gemini-3.8-flash"

# ------------------------------
# Safe Markdown rendering
# ------------------------------
# The answer HTML is put into the page as-is, so the model's reply must not be
# able to add its own tags or javascript: links.
SAFE_URL_PREFIXES = ("http://", "https://", "mailto:", "#")


class _DropUnsafeLinks(Treeprocessor):
    def run(self, root):
        for element in root.iter():
            for attr in ("href", "src"):
                value = element.get(attr)
                if value is not None and not value.strip().lower().startswith(SAFE_URL_PREFIXES):
                    del element.attrib[attr]


class _SafeMarkdown(Extension):
    def extendMarkdown(self, md):
        # Raw HTML in the reply is shown as text instead of being passed through
        md.preprocessors.deregister("html_block")
        md.inlinePatterns.deregister("html")
        md.treeprocessors.register(_DropUnsafeLinks(md), "drop_unsafe_links", 0)


# ------------------------------
# Flask App Setup
# ------------------------------
app = Flask(__name__)
app.secret_key = os.urandom(24)  # Needed for session storage

# ------------------------------
# Logging Setup
# ------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s]: %(message)s",
    # utf-8 so questions and messages with emoji or non-Latin text can be logged on Windows
    handlers=[logging.FileHandler("app.log", encoding="utf-8"), logging.StreamHandler()]
)

# ------------------------------
# Rate Limiter
# ------------------------------
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["20 per minute"]  # 20 requests per minute
)

# ------------------------------
# Routes
# ------------------------------
@app.route("/")
def index():
    # Initialize session chat history
    if "chat_history" not in session:
        session["chat_history"] = []
    return render_template("index.html")

@app.route("/ask", methods=["POST"])
@limiter.limit("5 per 10 seconds")  # Prevent flooding
def ask():
    try:
        data = request.get_json(silent=True)
        question = data.get("question") if isinstance(data, dict) else None
        user_input = question.strip() if isinstance(question, str) else ""

        if not user_input:
            return jsonify({"error": "⚠️ Question cannot be empty"}), 400

        logging.info(f"User asked: {user_input}")

        # Build the history locally; it is saved to the session only after a reply,
        # so a failed call does not leave an unanswered question behind
        history = session.get("chat_history", []) + [{"role": "user", "text": user_input}]

        # Send prompt with conversation history
        chat_input = "\n".join(
            f"{msg['role'].capitalize()}: {msg['text']}"
            for msg in history
        )

        # Call Gemini API
        response = client.models.generate_content(model=MODEL_NAME, contents=chat_input)

        # response.text is None when the reply has no text part (e.g. blocked)
        answer_text = (response.text or "").strip()
        if not answer_text:
            raise ValueError("⚠️ Empty response from Gemini API")

        # Append bot reply to history and save it
        history.append({"role": "assistant", "text": answer_text})
        session["chat_history"] = history

        # Convert markdown to HTML for better formatting
        answer_html = markdown(answer_text, extensions=[_SafeMarkdown()])

        return jsonify({"answer": answer_html})

    except Exception as e:
        logging.error(f"Error: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/clear", methods=["POST"])
def clear_history():
    session.pop("chat_history", None)
    return jsonify({"message": "Chat history cleared ✅"})

# ------------------------------
# Run Server
# ------------------------------
if __name__ == "__main__":
    app.run(debug=True)
