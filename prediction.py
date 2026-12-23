import pandas as pd
import numpy as np

from sklearn.linear_model import LinearRegression
from config import get_db_connection


def predict_sales():

    connection = get_db_connection()

    try:
        query = """
            SELECT
                order_date,
                SUM(quantity * unit_price) AS daily_sales
            FROM sales
            GROUP BY order_date
            ORDER BY order_date
        """

        df = pd.read_sql(query, connection)

    finally:
        connection.close()

    if len(df) < 2:
        return {"error": "At least 2 days of sales data are required."}

    df['order_date'] = pd.to_datetime(df['order_date'])

    start_date = df['order_date'].min()

    df['day_number'] = (
        df['order_date'] - start_date
    ).dt.days

    X = df[['day_number']]
    y = df['daily_sales']

    model = LinearRegression()
    model.fit(X, y)

    future_days = np.arange(
        df['day_number'].max() + 1,
        df['day_number'].max() + 8
    ).reshape(-1, 1)

    predictions = model.predict(future_days)

    results = []

    for i, amount in enumerate(predictions):

        future_date = (
            df['order_date'].max()
            + pd.Timedelta(days=i + 1)
        )

        results.append({
            "date": future_date.strftime("%Y-%m-%d"),
            "predicted_sales": round(max(0, float(amount)), 2)
        })

    return {
        "historical_days": len(df),
        "predictions": results
    }