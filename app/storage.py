"""Saves and loads everything in one SQLite file. The tables are described in schema.sql."""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

APP_FOLDER = Path(__file__).parent
JSON_COLUMNS = ("answers", "heard_words", "chosen_questions")


# Opens the database file, saves the changes at the end and closes it. An error cancels the changes.
@contextmanager
def open_database() -> Iterator[sqlite3.Connection]:
    path = Path(os.environ.get("DATABASE_FILE", "data/secondlook.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    database = sqlite3.connect(path)
    database.row_factory = sqlite3.Row
    try:
        with database:
            yield database
    finally:
        database.close()


# Creates the tables the first time the server starts.
def create_tables() -> None:
    with open_database() as database:
        database.executescript((APP_FOLDER / "schema.sql").read_text())


# Adds a phone we haven't seen. The sample jobs fill the log for a demo, unless SAMPLE_JOBS is "off".
def add_owner(owner_id: str) -> None:
    with open_database() as database:
        database.execute("INSERT INTO owners (id) VALUES (?)", (owner_id,))
    if os.environ.get("SAMPLE_JOBS") != "off":
        for sample in json.loads((APP_FOLDER / "sample_jobs.json").read_text()):
            update_job(add_job(owner_id), is_sample=True, **sample)


def owner_exists(owner_id: str) -> bool:
    with open_database() as database:
        return database.execute("SELECT 1 FROM owners WHERE id = ?", (owner_id,)).fetchone() is not None


# Loads his rates, or None if he hasn't set them yet.
def load_rates(owner_id: str) -> dict[str, int] | None:
    with open_database() as database:
        row = database.execute("SELECT rates FROM owners WHERE id = ?", (owner_id,)).fetchone()
    return json.loads(row["rates"]) if row["rates"] else None


def save_rates(owner_id: str, rates: dict[str, int]) -> None:
    with open_database() as database:
        database.execute("UPDATE owners SET rates = ? WHERE id = ?", (json.dumps(rates), owner_id))


# Loads what he told us about his business, or None if he hasn't yet.
def load_business(owner_id: str) -> dict[str, Any] | None:
    with open_database() as database:
        row = database.execute("SELECT * FROM businesses WHERE owner_id = ?", (owner_id,)).fetchone()
    return {**json.loads(row["details"]), "logo": row["logo"]} if row else None


# Saves his business. A logo from before stays.
def save_business(owner_id: str, details: dict[str, Any]) -> None:
    with open_database() as database:
        database.execute(
            "INSERT INTO businesses (owner_id, details) VALUES (?, ?) "
            "ON CONFLICT (owner_id) DO UPDATE SET details = excluded.details",
            (owner_id, json.dumps(details)),
        )


def save_logo(owner_id: str, logo: bytes) -> None:
    with open_database() as database:
        database.execute("UPDATE businesses SET logo = ? WHERE owner_id = ?", (logo, owner_id))


# Loads the quote of one job, or None if he hasn't agreed to a price yet.
def load_quote(job_id: int) -> dict[str, Any] | None:
    with open_database() as database:
        row = database.execute("SELECT * FROM quotes WHERE job_id = ?", (job_id,)).fetchone()
    return dict(row) if row else None


# Finds the number for his next new quote.
def next_quote_number(owner_id: str) -> int:
    with open_database() as database:
        row = database.execute(
            "SELECT MAX(number) AS last FROM quotes JOIN jobs ON jobs.id = job_id WHERE owner_id = ?",
            (owner_id,),
        ).fetchone()
    return (row["last"] or 0) + 1


def save_quote(job_id: int, number: int, customer_address: str, customer_phone: str, pdf: bytes) -> None:
    with open_database() as database:
        database.execute(
            "INSERT OR REPLACE INTO quotes (job_id, number, customer_address, customer_phone, pdf) "
            "VALUES (?, ?, ?, ?, ?)",
            (job_id, number, customer_address, customer_phone, pdf),
        )


# Turns a database row into a job, with the JSON columns unpacked. The owner id works like a password, so it stays here.
def unpack(row: sqlite3.Row) -> dict[str, Any]:
    job = {**dict(row), **{column: json.loads(row[column]) for column in JSON_COLUMNS}}
    del job["owner_id"]
    return job


def add_job(owner_id: str) -> int:
    with open_database() as database:
        job_id = database.execute("INSERT INTO jobs (owner_id) VALUES (?)", (owner_id,)).lastrowid
    assert job_id is not None
    return job_id


# Deletes a job that never got any words.
def remove_empty_job(job_id: int) -> None:
    with open_database() as database:
        database.execute("DELETE FROM recordings WHERE job_id = ?", (job_id,))
        database.execute("DELETE FROM jobs WHERE id = ?", (job_id,))


# Loads one job. It must belong to this owner, so nobody can open another owner's job by guessing its number.
def load_job(owner_id: str, job_id: int) -> dict[str, Any] | None:
    with open_database() as database:
        row = database.execute(
            "SELECT * FROM jobs WHERE id = ? AND owner_id = ?", (job_id, owner_id)
        ).fetchone()
    return unpack(row) if row else None


# Loads all his jobs, newest first.
def load_jobs(owner_id: str) -> list[dict[str, Any]]:
    with open_database() as database:
        rows = database.execute(
            "SELECT * FROM jobs WHERE owner_id = ? ORDER BY id DESC", (owner_id,)
        ).fetchall()
    return [unpack(row) for row in rows]


# Changes the given columns of one job. The column names come from our code, never from the phone.
def update_job(job_id: int, **changes: Any) -> None:
    values = [json.dumps(value) if column in JSON_COLUMNS else value for column, value in changes.items()]
    columns = ", ".join(f"{column} = ?" for column in changes)
    with open_database() as database:
        database.execute(f"UPDATE jobs SET {columns} WHERE id = ?", (*values, job_id))


def add_recording(
    job_id: int, text: str | None, audio: bytes | None, file_name: str | None, question: str | None
) -> None:
    with open_database() as database:
        database.execute(
            "INSERT INTO recordings (job_id, text, audio, file_name, question) VALUES (?, ?, ?, ?, ?)",
            (job_id, text, audio, file_name, question),
        )


# Loads what the AI hasn't read yet, oldest first.
def load_unread_recordings(job_id: int) -> list[dict[str, Any]]:
    with open_database() as database:
        rows = database.execute(
            "SELECT * FROM recordings WHERE job_id = ? AND NOT is_read ORDER BY id", (job_id,)
        )
        return [dict(row) for row in rows]


# Loads everything he said about this job as text, oldest first.
def load_words(job_id: int) -> list[str]:
    with open_database() as database:
        rows = database.execute(
            "SELECT text FROM recordings WHERE job_id = ? AND text != '' ORDER BY id", (job_id,)
        )
        return [row["text"] for row in rows]


# Adds something that is not in the decision table to a job: a new remark, or one of his own questions.
def add_remark(
    job_id: int,
    words: str,
    own_question_id: int | None = None,
    hours: float | None = None,
    is_asked: bool = False,
) -> None:
    with open_database() as database:
        database.execute(
            "INSERT INTO remarks (job_id, words, own_question_id, hours, is_asked) VALUES (?, ?, ?, ?, ?)",
            (job_id, words, own_question_id, hours, is_asked),
        )


# Loads the remarks of a job, oldest first. "last_hours" is what he added last time, or None for a new remark.
def load_remarks(job_id: int) -> list[dict[str, Any]]:
    with open_database() as database:
        rows = database.execute(
            "SELECT remarks.*, own_questions.hours AS last_hours FROM remarks "
            "LEFT JOIN own_questions ON own_questions.id = own_question_id WHERE job_id = ? ORDER BY remarks.id",
            (job_id,),
        )
        return [dict(row) for row in rows]


def save_remark_hours(remark_id: int, hours: float) -> None:
    with open_database() as database:
        database.execute("UPDATE remarks SET hours = ? WHERE id = ?", (hours, remark_id))


# Takes a remark off the job. If it is one of his own questions, the next jobs don't ask it either.
def remove_remark(job_id: int, remark_id: int) -> None:
    remark = (remark_id, job_id)
    with open_database() as database:
        database.execute(
            "UPDATE own_questions SET is_removed = 1 "
            "WHERE id = (SELECT own_question_id FROM remarks WHERE id = ? AND job_id = ?)",
            remark,
        )
        database.execute("DELETE FROM remarks WHERE id = ? AND job_id = ?", remark)


def remove_unanswered_own_questions(job_id: int) -> None:
    with open_database() as database:
        database.execute("DELETE FROM remarks WHERE job_id = ? AND is_asked AND hours IS NULL", (job_id,))


# Loads the own questions of the owner of this job, newest first.
def load_own_questions(job_id: int) -> list[dict[str, Any]]:
    with open_database() as database:
        rows = database.execute(
            "SELECT id, words, hours FROM own_questions "
            "WHERE owner_id = (SELECT owner_id FROM jobs WHERE id = ?) AND NOT is_removed ORDER BY id DESC",
            (job_id,),
        )
        return [dict(row) for row in rows]


# Connects a remark to one of his own questions.
def link_remark(remark_id: int, question_id: int) -> None:
    with open_database() as database:
        database.execute("UPDATE remarks SET own_question_id = ? WHERE id = ?", (question_id, remark_id))


# Turns a remark into a question that his next jobs will ask.
def add_own_question(job_id: int, remark_id: int, words: str, hours: float) -> None:
    with open_database() as database:
        question_id = database.execute(
            "INSERT INTO own_questions (owner_id, words, hours) SELECT owner_id, ?, ? FROM jobs WHERE id = ?",
            (words, hours, job_id),
        ).lastrowid
        database.execute("UPDATE remarks SET own_question_id = ? WHERE id = ?", (question_id, remark_id))


def update_own_question(question_id: int, hours: float) -> None:
    with open_database() as database:
        database.execute("UPDATE own_questions SET hours = ? WHERE id = ?", (hours, question_id))


# Keeps the text of a recording and deletes the sound, which is no longer needed.
def save_transcript(recording_id: int, text: str) -> None:
    with open_database() as database:
        database.execute("UPDATE recordings SET text = ?, audio = NULL WHERE id = ?", (text, recording_id))


def mark_as_read(recording_id: int) -> None:
    with open_database() as database:
        database.execute("UPDATE recordings SET is_read = 1 WHERE id = ?", (recording_id,))
