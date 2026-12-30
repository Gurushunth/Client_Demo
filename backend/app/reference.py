"""Configurable vocabulary: organisation types, person types and their fields.

These are the starting rows. They live in database tables, so a client-specific
type (for example "hospital") is a new row, not a code change.
"""

ORG_TYPES = [
    ("school", "School", ["student", "faculty", "staff"]),
    ("college", "College", ["student", "faculty", "staff"]),
    ("university", "University", ["student", "faculty", "staff"]),
    ("it_company", "IT company", ["employee", "staff"]),
    ("industry", "Industry", ["employee", "staff", "driver"]),
    ("logistics", "Logistics", ["driver", "employee", "staff"]),
]


def _f(key: str, label: str, kind: str = "text") -> dict:
    return {"key": key, "label": label, "type": kind}


PERSON_TYPES = [
    ("student", "Student", "Students", [
        _f("roll_number", "Roll number"), _f("class_year", "Class / year"),
        _f("section", "Section"), _f("programme", "Programme"), _f("cgpa", "CGPA", "number"),
        _f("skills", "Skills", "list"), _f("guardian_name", "Guardian"),
        _f("residence", "Residence"),
    ]),
    ("faculty", "Faculty", "Faculty", [
        _f("employee_id", "Employee ID"), _f("designation", "Designation"),
        _f("qualification", "Qualification"), _f("specialisation", "Specialisation"),
        _f("experience_years", "Experience (years)", "number"), _f("skills", "Skills", "list"),
    ]),
    ("employee", "Employee", "Employees", [
        _f("employee_id", "Employee ID"), _f("designation", "Designation"),
        _f("grade", "Grade"), _f("skills", "Skills", "list"),
        _f("experience_years", "Experience (years)", "number"), _f("work_mode", "Work mode"),
    ]),
    ("driver", "Driver", "Drivers", [
        _f("employee_id", "Employee ID"), _f("vehicle_number", "Vehicle number"),
        _f("vehicle_type", "Vehicle type"), _f("route", "Route"),
        _f("experience_years", "Experience (years)", "number"), _f("shift", "Shift"),
    ]),
    ("staff", "Support staff", "Support staff", [
        _f("employee_id", "Employee ID"), _f("designation", "Designation"),
        _f("experience_years", "Experience (years)", "number"), _f("shift", "Shift"),
    ]),
]

STATUSES = {
    "active": "Active", "inactive": "Inactive", "on_leave": "On leave", "alumni": "Alumni",
}
GENDERS = ["Female", "Male", "Other"]
ACTIVITY_KINDS = {
    "hackathon": "Hackathon", "internship": "Internship", "certification": "Certification",
    "training": "Training", "workshop": "Workshop", "competition": "Competition",
}
ROLES = {
    "super_admin": "Super admin", "org_admin": "Organisation admin",
    "dept_staff": "Department staff", "viewer": "Viewer",
}
