# db.py
import uuid

# Temporary in-memory storage
PROJECTS = []

def add_project(entry):
    entry["id"] = str(uuid.uuid4())
    PROJECTS.append(entry)
    return entry

def get_all_projects():
    return PROJECTS
