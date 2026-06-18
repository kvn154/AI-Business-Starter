import os

from ai_business_starter.app.dash_app import create_app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("AI_BUSINESS_PORT", "8050")), debug=False)
