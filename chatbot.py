import os
import json
from dotenv import load_dotenv
from google import genai
from config import get_db_connection

load_dotenv()

client = genai.Client(
    api_key=os.getenv("GEMINI_API_KEY")
)


def get_sales_data():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        # Overall business summary
        cursor.execute("""
            SELECT
                SUM(quantity * unit_price) AS revenue,
                SUM(quantity * (unit_price - cost_price)) AS profit,
                COUNT(*) AS total_orders,
                COUNT(DISTINCT customer_name) AS customers
            FROM sales
        """)

        summary = cursor.fetchone()

        # Product performance
        cursor.execute("""
            SELECT
                product,
                SUM(quantity) AS quantity_sold,
                SUM(quantity * unit_price) AS revenue
            FROM sales
            GROUP BY product
            ORDER BY revenue DESC
        """)

        products = cursor.fetchall()

        # City performance
        cursor.execute("""
            SELECT
                city,
                SUM(quantity * unit_price) AS revenue
            FROM sales
            GROUP BY city
            ORDER BY revenue DESC
        """)

        cities = cursor.fetchall()

        return {
            "summary": summary,
            "products": products,
            "cities": cities
        }

    finally:
        cursor.close()
        connection.close()


def ask_business_question(question):

    try:
        sales_data = get_sales_data()

        prompt = f"""
        You are an AI Business Intelligence Assistant.

        Analyse the following real business sales data.

        BUSINESS DATA:
        {json.dumps(sales_data, default=str)}

        USER QUESTION:
        {question}

        Instructions:
        1. Answer using the provided business data.
        2. Give accurate numerical information.
        3. Use Indian Rupees (₹) for money.
        4. Explain answers in simple language.
        5. Give useful business suggestions when appropriate.
        6. Never invent missing data.
        """

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt
        )

        return response.text

    except Exception as e:
        print("Chatbot Error:", e)
        return "Sorry! I couldn't analyse your business data right now."