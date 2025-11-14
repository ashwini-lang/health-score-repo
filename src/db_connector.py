# db_connector.py — PostgreSQL Connector for Health Rule Engine

import psycopg2
import pandas as pd
import os
from dotenv import load_dotenv

# Load Environment Variables
load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "port": os.getenv("DB_PORT"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "dbname": os.getenv("DB_NAME")
}

def fetch_medical_data():
    """
    Fetches all medical QnA data with category names.
    """

    query = """
        SELECT
            qna.qna_id,
            qna.proposer_id,
            qna.category_id,
            cat.category_name,
            qna.sub_category,

            qna.are_you_on_any_medication,
            qna.are_you_on_any_medication_details,

            qna.when_were_you_diagnosed,
            qna.when_were_you_diagnosed_details,

            qna.have_you_experienced_any_complications,
            qna.have_you_experienced_any_complications_details,

            qna.have_you_been_hospitalized,
            qna.have_you_been_hospitalized_details,

            qna.any_recent_tests,
            qna.any_recent_tests_details,

            qna.any_recent_treatment,
            qna.any_recent_treatment_details,

            qna.has_any_surgery_or_biopsy_been_performed,
            qna.has_any_surgery_or_biopsy_been_performed_details,

            qna.any_recurrences,
            qna.any_recurrences_details,

            qna.when_was_your_last_consultation,
            qna.when_was_your_last_consultation_details,

            qna.additional_question1, qna.additional_answer1,
            qna.additional_question2, qna.additional_answer2,
            qna.additional_question3, qna.additional_answer3,
            qna.additional_question4, qna.additional_answer4,
            qna.additional_question5, qna.additional_answer5,
            qna.additional_question6, qna.additional_answer6,
            qna.additional_question7, qna.additional_answer7,
            qna.additional_question8, qna.additional_answer8

        FROM medical_questions_and_answers qna
        LEFT JOIN medical_categories cat
            ON qna.category_id = cat.category_id
    """

    try:
        conn = psycopg2.connect(**DB_CONFIG)
        df = pd.read_sql(query, conn)
        conn.close()

        print(f"✅ Successfully fetched {len(df)} records from PostgreSQL.")
        return df

    except Exception as e:
        print(f"❌ Database fetch failed: {e}")
        return pd.DataFrame()


def fetch_additional_questions():

    query = """
        SELECT
            question_id,
            category_id,
            question_text
        FROM additional_medical_questions
    """

    try:
        conn = psycopg2.connect(**DB_CONFIG)
        df = pd.read_sql(query, conn)
        conn.close()

        print(f"✅ Loaded {len(df)} additional medical questions.")
        return df

    except Exception as e:
        print(f"❌ Could not fetch additional questions: {e}")
        return pd.DataFrame()


if __name__ == "__main__":
    df = fetch_medical_data()
    print(df.head(3))
