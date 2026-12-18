"""Authoritative OneCore product registry, module catalogues, and dependency engines.

This module is the single source of truth for:
1. Platform products and their official development priority & release status.
   OneCore Education is Priority 1 and Healthcare is Priority 2.
2. Education institution types (Junior School, Senior School, Combined School,
   College, TVET Institution, University, and Custom) with tailored terminology
   and configuration schemas.
3. All 15 Education module groups (A-O) with honest implementation, acceptance,
   and availability statuses, mandatory flags, dependencies, permissions, and
   runtime API prefix mappings.
4. Product-scoped service package templates.
5. Product-specific dependency & deactivation validation engines.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.core.module_registry import MODULE_BY_KEY, MODULE_CATALOG, MODULE_GROUPS

# ---------------------------------------------------------------------------
# 1. Official Product Catalogue (Section 2 & Section 3)
# ---------------------------------------------------------------------------

PRODUCT_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "product_key": "onecore-education",
        "legacy_product_keys": ["onecore-school"],
        "name": "OneCore Education",
        "short_name": "Education",
        "category": "education",
        "description": (
            "Unified multi-tenant education management platform for Junior Schools, "
            "Senior Schools, Combined Schools, Colleges, TVET Institutions, and Universities."
        ),
        "development_priority": 1,
        "development_status": "active",
        "release_status": "active",
        "available_for_provisioning": True,
        "is_first_supported_product": True,
        "badge": "Active · Priority 1",
        "supported_institution_types": [
            "junior_school",
            "senior_school",
            "combined_school",
            "college",
            "tvet",
            "university",
            "custom",
        ],
        "mandatory_modules": [
            "edu.institution_profile",
            "edu.academic_structure",
            "edu.roles_permissions",
            "edu.system_audit",
        ],
        "required_permissions": ["organizations.manage", "school.read"],
        "configuration_schema": {
            "fields": [
                "institution_type",
                "academic_year_label",
                "calendar_cycle_type",
                "grading_system",
                "default_language",
            ],
        },
        "notes": "First officially supported OneCore product prioritized for commercial release.",
    },
    {
        "product_key": "onecore-healthcare",
        "legacy_product_keys": [],
        "name": "OneCore Healthcare",
        "short_name": "Healthcare",
        "category": "healthcare",
        "description": (
            "Hospital administration, clinical encounters, wards, pharmacy, and laboratory workflows."
        ),
        "development_priority": 2,
        "development_status": "active",
        "release_status": "active",
        "available_for_provisioning": True,
        "is_first_supported_product": False,
        "badge": "Active · Priority 2",
        "supported_institution_types": ["hospital", "clinic", "pharmacy", "laboratory"],
        "mandatory_modules": ["hospital"],
        "required_permissions": ["organizations.manage"],
        "configuration_schema": {
            "fields": ["institution_type", "registration_number", "country", "timezone"],
        },
        "notes": (
            "Provisioning requires a valid HEALTHCARE_PHI_ENCRYPTION_KEY. Clinical operations "
            "remain gated by healthcare roles, branch scope, patient grants, and consent. "
            "Production deployment still requires clinical UAT and the healthcare release checklist."
        ),
    },
    {
        "product_key": "onecore-sacco",
        "legacy_product_keys": [],
        "name": "OneCore SACCO",
        "short_name": "SACCO",
        "category": "financial_institutions",
        "description": (
            "Member registration, savings accounts, share capital, loans, guarantors, and SACCO accounting."
        ),
        "development_priority": 3,
        "development_status": "planned",
        "release_status": "unavailable",
        "available_for_provisioning": False,
        "is_first_supported_product": False,
        "badge": "Planned · Priority 3",
        "supported_institution_types": ["sacco", "microfinance"],
        "mandatory_modules": [],
        "required_permissions": [],
        "configuration_schema": {"fields": []},
        "notes": (
            "Scheduled after OneCore Education and OneCore Healthcare. "
            "Not available for client provisioning."
        ),
    },
    {
        "product_key": "onecore-industry-suite",
        "legacy_product_keys": ["onecore-property", "onecore-hospitality", "onecore-industry"],
        "name": "OneCore Sector Suite (Hospitality, Property & Industry)",
        "short_name": "Sector Suite",
        "category": "industry",
        "description": (
            "Future multi-sector industry products (Property, Hospitality, Manufacturing, and Retail)."
        ),
        "development_priority": 4,
        "development_status": "planned",
        "release_status": "unavailable",
        "available_for_provisioning": False,
        "is_first_supported_product": False,
        "badge": "Planned · Priority 4",
        "supported_institution_types": ["property", "hotel", "restaurant", "manufacturing"],
        "mandatory_modules": [],
        "required_permissions": [],
        "configuration_schema": {"fields": []},
        "notes": (
            "Queued after core priority products pass release acceptance. "
            "Not available for client provisioning."
        ),
    },
)

PRODUCT_BY_KEY: dict[str, dict[str, Any]] = {p["product_key"]: p for p in PRODUCT_CATALOG}

HEALTHCARE_INSTITUTION_TYPES: tuple[dict[str, Any], ...] = (
    {
        "key": "hospital",
        "name": "Hospital",
        "description": "Multi-department facility with patient administration and clinical workflows.",
        "default_modules": ["hospital"],
        "recommended_structure": {},
    },
    {
        "key": "clinic",
        "name": "Clinic",
        "description": "Outpatient facility with patient registration, appointments, and clinical encounters.",
        "default_modules": ["hospital"],
        "recommended_structure": {},
    },
    {
        "key": "pharmacy",
        "name": "Pharmacy",
        "description": "Pharmacy operator with inventory, medicine dispensing, and billing workflows.",
        "default_modules": ["pharmacy"],
        "recommended_structure": {},
    },
    {
        "key": "laboratory",
        "name": "Laboratory",
        "description": "Diagnostic laboratory with clinical orders, samples, and result workflows.",
        "default_modules": ["laboratory"],
        "recommended_structure": {},
    },
)
HEALTHCARE_MODULE_KEYS: frozenset[str] = frozenset(
    {"hospital", "pharmacy", "laboratory", "billing", "inventory"}
)
HEALTHCARE_MANDATORY_BY_INSTITUTION_TYPE: dict[str, tuple[str, ...]] = {
    "hospital": ("hospital",),
    "clinic": ("hospital",),
    "pharmacy": ("pharmacy",),
    "laboratory": ("laboratory",),
}
HEALTHCARE_MODULE_GROUPS: tuple[dict[str, Any], ...] = tuple(
    {**group, "code": str(group["order"])}
    for group in MODULE_GROUPS
    if any(module["key"] in HEALTHCARE_MODULE_KEYS and module["group"] == group["key"] for module in MODULE_CATALOG)
)
HEALTHCARE_MODULES: tuple[dict[str, Any], ...] = tuple(
    {
        **module,
        "product_key": "onecore-healthcare",
        "nav_label": module["name"],
        "mandatory": False,
        "recommended": module["key"] in {"hospital", "pharmacy", "laboratory"},
        "institution_types": list(HEALTHCARE_MANDATORY_BY_INSTITUTION_TYPE),
        "institution_specific": True,
        "implementation_status": "implemented",
        "acceptance_status": "requires_configuration",
        "availability_status": "available",
        "selectable": True,
        "requires_configuration": True,
        "required_permissions": [],
        "runtime_modules": [module["key"]],
        "api_prefixes": ["/api/v1/healthcare"] if module["key"] in {"hospital", "pharmacy", "laboratory"} else [],
    }
    for module in MODULE_CATALOG
    if module["key"] in HEALTHCARE_MODULE_KEYS
)
HEALTHCARE_MODULE_BY_KEY: dict[str, dict[str, Any]] = {module["key"]: module for module in HEALTHCARE_MODULES}


def resolve_product_key(product_key: str) -> str | None:
    normalized = (product_key or "").strip().lower()
    if normalized in PRODUCT_BY_KEY:
        return normalized
    for prod in PRODUCT_CATALOG:
        if normalized in prod.get("legacy_product_keys", []):
            return prod["product_key"]
    return None


# ---------------------------------------------------------------------------
# 2. Education Institution Types & Terminology (Section 4 Step 2 & Step 6)
# ---------------------------------------------------------------------------

EDUCATION_INSTITUTION_TYPES: tuple[dict[str, Any], ...] = (
    {
        "key": "junior_school",
        "name": "Junior School",
        "description": "Primary / Junior Secondary institution structured around grades, streams, terms, and CBC/school assessments.",
        "terminology": {
            "learner": "Learner",
            "learners": "Learners",
            "instructor": "Teacher",
            "instructors": "Teachers",
            "cohort": "Grade / Class",
            "cohorts": "Grades & Streams",
            "period": "Term",
            "periods": "Terms",
            "curriculum": "Learning Areas & Subjects",
            "assessment": "School Assessment & Report Card",
        },
        "default_calendar_type": "terms",
        "default_period_names": ["Term 1", "Term 2", "Term 3"],
        "default_grading_system": "cbc",
        "recommended_structure": {
            "grades": ["Grade 1", "Grade 2", "Grade 3", "Grade 4", "Grade 5", "Grade 6", "Grade 7", "Grade 8", "Grade 9"],
            "streams": ["East", "West"],
        },
        "default_modules": [
            "edu.institution_profile", "edu.campus_branch_setup", "edu.academic_structure",
            "edu.roles_permissions", "edu.system_audit", "edu.admissions", "edu.applicant_verification",
            "edu.student_enrolment", "edu.class_programme_placement", "edu.student_records",
            "edu.guardian_records", "edu.student_promotions", "edu.classes_streams_subjects",
            "edu.attendance", "edu.teacher_portal", "edu.examinations", "edu.marks_moderation",
            "edu.results_publishing", "edu.fee_structures", "edu.student_billing", "edu.fee_payments",
            "edu.finance_ledger_reconciliation", "edu.parent_portal", "edu.parent_notifications",
            "edu.staff_profiles", "edu.institution_notifications", "edu.education_analytics_reports",
        ],
    },
    {
        "key": "senior_school",
        "name": "Senior School",
        "description": "Secondary / Senior School structured around forms/grades, streams, academic terms, subject pathways, and national-exam prep.",
        "terminology": {
            "learner": "Student",
            "learners": "Students",
            "instructor": "Teacher",
            "instructors": "Teachers",
            "cohort": "Form / Grade & Stream",
            "cohorts": "Forms & Streams",
            "period": "Term",
            "periods": "Terms",
            "curriculum": "Subjects & Pathways",
            "assessment": "Exam & Report Card",
        },
        "default_calendar_type": "terms",
        "default_period_names": ["Term 1", "Term 2", "Term 3"],
        "default_grading_system": "844",
        "recommended_structure": {
            "grades": ["Grade 10", "Grade 11", "Grade 12"],
            "streams": ["North", "South"],
        },
        "default_modules": [
            "edu.institution_profile", "edu.campus_branch_setup", "edu.academic_structure",
            "edu.roles_permissions", "edu.system_audit", "edu.admissions", "edu.applicant_verification",
            "edu.student_enrolment", "edu.class_programme_placement", "edu.student_records",
            "edu.guardian_records", "edu.student_promotions", "edu.student_clearance",
            "edu.classes_streams_subjects", "edu.attendance", "edu.teacher_portal",
            "edu.examinations", "edu.marks_moderation", "edu.results_publishing", "edu.transcripts",
            "edu.fee_structures", "edu.student_billing", "edu.fee_payments",
            "edu.finance_ledger_reconciliation", "edu.parent_portal", "edu.parent_notifications",
            "edu.staff_profiles", "edu.institution_notifications", "edu.education_analytics_reports",
        ],
    },
    {
        "key": "combined_school",
        "name": "Combined Junior & Senior School",
        "description": "Integrated K-12 campus running both Junior and Senior pathways with unified admissions, grading, and guardian portal.",
        "terminology": {
            "learner": "Student",
            "learners": "Students",
            "instructor": "Teacher",
            "instructors": "Teachers",
            "cohort": "Grade / Stream",
            "cohorts": "Grades & Streams",
            "period": "Term",
            "periods": "Terms",
            "curriculum": "Subjects & Learning Areas",
            "assessment": "Assessments & Report Cards",
        },
        "default_calendar_type": "terms",
        "default_period_names": ["Term 1", "Term 2", "Term 3"],
        "default_grading_system": "cbc",
        "recommended_structure": {
            "grades": ["Grade 7", "Grade 8", "Grade 9", "Grade 10", "Grade 11", "Grade 12"],
            "streams": ["A", "B"],
        },
        "default_modules": [
            "edu.institution_profile", "edu.campus_branch_setup", "edu.academic_structure",
            "edu.roles_permissions", "edu.system_audit", "edu.admissions", "edu.applicant_verification",
            "edu.student_enrolment", "edu.class_programme_placement", "edu.student_records",
            "edu.guardian_records", "edu.student_promotions", "edu.student_clearance",
            "edu.classes_streams_subjects", "edu.attendance", "edu.teacher_portal",
            "edu.examinations", "edu.marks_moderation", "edu.results_publishing", "edu.transcripts",
            "edu.fee_structures", "edu.student_billing", "edu.fee_payments",
            "edu.finance_ledger_reconciliation", "edu.parent_portal", "edu.parent_notifications",
            "edu.staff_profiles", "edu.institution_notifications", "edu.education_analytics_reports",
        ],
    },
    {
        "key": "college",
        "name": "College",
        "description": "Tertiary / diploma college organized around intakes, departments, courses, trainers/lecturers, and certifications.",
        "terminology": {
            "learner": "Trainee / Student",
            "learners": "Students",
            "instructor": "Lecturer / Trainer",
            "instructors": "Lecturers & Trainers",
            "cohort": "Intake & Course",
            "cohorts": "Intakes & Courses",
            "period": "Term / Semester",
            "periods": "Intakes & Terms",
            "curriculum": "Programmes & Course Units",
            "assessment": "Examinations & Certifications",
        },
        "default_calendar_type": "intakes",
        "default_period_names": ["January Intake", "May Intake", "September Intake"],
        "default_grading_system": "percentage",
        "recommended_structure": {
            "departments": ["Business & Management", "Information Technology"],
            "programmes": ["Diploma in Business Management", "Certificate in ICT"],
            "intakes": ["Jan 2026", "Sep 2026"],
        },
        "default_modules": [
            "edu.institution_profile", "edu.campus_branch_setup", "edu.academic_structure",
            "edu.roles_permissions", "edu.system_audit", "edu.admissions", "edu.applicant_verification",
            "edu.student_enrolment", "edu.class_programme_placement", "edu.student_records",
            "edu.student_promotions", "edu.student_clearance", "edu.faculties_departments_programmes",
            "edu.units_prerequisites_lecturers", "edu.attendance", "edu.teacher_portal",
            "edu.examinations", "edu.marks_moderation", "edu.results_publishing", "edu.transcripts",
            "edu.fee_structures", "edu.student_billing", "edu.fee_payments",
            "edu.finance_ledger_reconciliation", "edu.student_portal", "edu.student_service_requests",
            "edu.registrar_records", "edu.graduation_management", "edu.tvet_competency_assessment",
            "edu.course_registration", "edu.staff_profiles", "edu.institution_notifications",
            "edu.education_analytics_reports",
        ],
    },
    {
        "key": "tvet",
        "name": "TVET Institution",
        "description": "Technical & Vocational Education and Training institute with trades, modular units, CBET competency assessment, and intakes.",
        "terminology": {
            "learner": "Trainee",
            "learners": "Trainees",
            "instructor": "Trainer",
            "instructors": "Trainers",
            "cohort": "Trade Intake",
            "cohorts": "Intakes & Trade Cohorts",
            "period": "Term / Intake",
            "periods": "Terms & Intakes",
            "curriculum": "Trades, Occupational Standards & Units",
            "assessment": "Competency Assessment & Trade Exam",
        },
        "default_calendar_type": "intakes",
        "default_period_names": ["Term 1 (Jan Intake)", "Term 2 (May Intake)", "Term 3 (Sep Intake)"],
        "default_grading_system": "competency",
        "recommended_structure": {
            "departments": ["Electrical & Electronics", "Building & Civil Engineering", "ICT & Computing"],
            "programmes": ["Artisan Certificate", "Craft Certificate", "Diploma (Level 6)"],
            "intakes": ["Jan Intake", "May Intake", "Sep Intake"],
        },
        "default_modules": [
            "edu.institution_profile", "edu.campus_branch_setup", "edu.academic_structure",
            "edu.roles_permissions", "edu.system_audit", "edu.admissions", "edu.applicant_verification",
            "edu.student_enrolment", "edu.class_programme_placement", "edu.student_records",
            "edu.student_promotions", "edu.student_clearance", "edu.faculties_departments_programmes",
            "edu.units_prerequisites_lecturers", "edu.attendance", "edu.teacher_portal",
            "edu.examinations", "edu.marks_moderation", "edu.results_publishing", "edu.transcripts",
            "edu.fee_structures", "edu.student_billing", "edu.fee_payments",
            "edu.finance_ledger_reconciliation", "edu.student_portal", "edu.student_service_requests",
            "edu.registrar_records", "edu.graduation_management", "edu.tvet_competency_assessment",
            "edu.staff_profiles", "edu.institution_notifications", "edu.education_analytics_reports",
        ],
    },
    {
        "key": "university",
        "name": "University",
        "description": "Higher-education university with campuses, faculties, departments, programmes, semesters, course registration, GPA, transcripts, and graduation.",
        "terminology": {
            "learner": "Student",
            "learners": "Students",
            "instructor": "Lecturer",
            "instructors": "Faculty & Lecturers",
            "cohort": "Programme Cohort",
            "cohorts": "Programmes & Cohorts",
            "period": "Semester",
            "periods": "Semesters",
            "curriculum": "Faculties, Programmes & Course Units",
            "assessment": "Examinations, GPA & Transcripts",
        },
        "default_calendar_type": "semesters",
        "default_period_names": ["Semester 1", "Semester 2", "Semester 3 (Supplementary)"],
        "default_grading_system": "gpa_4",
        "recommended_structure": {
            "faculties": ["Faculty of Science & Technology", "School of Business"],
            "departments": ["Computer Science", "Business Administration"],
            "programmes": ["BSc Computer Science", "Bachelor of Commerce"],
        },
        "default_modules": [
            "edu.institution_profile", "edu.campus_branch_setup", "edu.academic_structure",
            "edu.roles_permissions", "edu.system_audit", "edu.admissions", "edu.applicant_verification",
            "edu.student_enrolment", "edu.class_programme_placement", "edu.student_records",
            "edu.student_promotions", "edu.student_clearance", "edu.faculties_departments_programmes",
            "edu.units_prerequisites_lecturers", "edu.attendance", "edu.teacher_portal",
            "edu.examinations", "edu.marks_moderation", "edu.results_publishing", "edu.transcripts",
            "edu.fee_structures", "edu.student_billing", "edu.fee_payments",
            "edu.finance_ledger_reconciliation", "edu.student_portal", "edu.student_service_requests",
            "edu.registrar_records", "edu.graduation_management", "edu.course_registration",
            "edu.gpa_credit_engine", "edu.staff_profiles", "edu.hr_leave_payroll",
            "edu.institution_notifications", "edu.education_analytics_reports",
        ],
    },
    {
        "key": "custom",
        "name": "Custom Education Institution",
        "description": "Configurable education institution model for specialized academies, seminaries, or hybrid training centres.",
        "terminology": {
            "learner": "Learner",
            "learners": "Learners",
            "instructor": "Instructor",
            "instructors": "Instructors",
            "cohort": "Cohort",
            "cohorts": "Cohorts",
            "period": "Academic Period",
            "periods": "Academic Periods",
            "curriculum": "Programmes & Subjects",
            "assessment": "Assessments & Results",
        },
        "default_calendar_type": "semesters",
        "default_period_names": ["Period 1", "Period 2"],
        "default_grading_system": "percentage",
        "recommended_structure": {
            "departments": ["General Studies"],
        },
        "default_modules": [
            "edu.institution_profile", "edu.campus_branch_setup", "edu.academic_structure",
            "edu.roles_permissions", "edu.system_audit", "edu.admissions", "edu.student_enrolment",
            "edu.student_records", "edu.classes_streams_subjects", "edu.faculties_departments_programmes",
            "edu.attendance", "edu.examinations", "edu.marks_moderation", "edu.results_publishing",
            "edu.fee_structures", "edu.student_billing", "edu.fee_payments",
            "edu.finance_ledger_reconciliation", "edu.institution_notifications",
            "edu.education_analytics_reports",
        ],
    },
)

INSTITUTION_TYPE_BY_KEY: dict[str, dict[str, Any]] = {t["key"]: t for t in EDUCATION_INSTITUTION_TYPES}


# ---------------------------------------------------------------------------
# 3. Education 15-Group Module Catalogue (Sections 5.A - 5.O)
# ---------------------------------------------------------------------------

EDUCATION_MODULE_GROUPS: tuple[dict[str, Any], ...] = (
    {"key": "institution_admin", "code": "A", "name": "Institution Administration", "order": 10},
    {"key": "admissions_enrolment", "code": "B", "name": "Admissions and Enrolment", "order": 20},
    {"key": "student_management", "code": "C", "name": "Student Management", "order": 30},
    {"key": "academic_management", "code": "D", "name": "Academic Management", "order": 40},
    {"key": "teaching_learning", "code": "E", "name": "Teaching and Learning", "order": 50},
    {"key": "examinations_results", "code": "F", "name": "Examinations and Results", "order": 60},
    {"key": "finance_payments", "code": "G", "name": "Finance and Payments", "order": 70},
    {"key": "parent_guardian", "code": "H", "name": "Parent and Guardian Services", "order": 80},
    {"key": "student_services", "code": "I", "name": "Student Services", "order": 90},
    {"key": "registrar_office", "code": "J", "name": "Registrar and Academic Office", "order": 100},
    {"key": "college_tvet_services", "code": "K", "name": "College and TVET Services", "order": 110},
    {"key": "university_services", "code": "L", "name": "University Services", "order": 120},
    {"key": "library_campus", "code": "M", "name": "Library and Campus Services", "order": 130},
    {"key": "staff_hr", "code": "N", "name": "Staff and Human Resources", "order": 140},
    {"key": "communication_reporting", "code": "O", "name": "Communication and Reporting", "order": 150},
)

ALL_INSTITUTION_TYPES = [t["key"] for t in EDUCATION_INSTITUTION_TYPES]
SCHOOL_TYPES = ["junior_school", "senior_school", "combined_school", "custom"]
TERTIARY_TYPES = ["college", "tvet", "university", "custom"]
VOCATIONAL_TYPES = ["college", "tvet", "custom"]
HIGHER_ED_TYPES = ["university", "college", "custom"]


def _edu_mod(
    key: str,
    name: str,
    group: str,
    description: str,
    *,
    dependencies: list[str] | None = None,
    mandatory: bool = False,
    recommended: bool = True,
    institution_types: list[str] | None = None,
    implementation_status: str = "implemented",
    acceptance_status: str = "verified",
    availability_status: str = "available",
    requires_configuration: bool = False,
    required_permissions: list[str] | None = None,
    runtime_modules: list[str] | None = None,
    api_prefixes: list[str] | None = None,
    nav_label: str | None = None,
) -> dict[str, Any]:
    return {
        "key": key,
        "product_key": "onecore-education",
        "group": group,
        "name": name,
        "nav_label": nav_label or name,
        "description": description,
        "dependencies": dependencies or [],
        "mandatory": mandatory,
        "recommended": recommended,
        "institution_types": institution_types or ALL_INSTITUTION_TYPES,
        "institution_specific": institution_types is not None and set(institution_types) != set(ALL_INSTITUTION_TYPES),
        "implementation_status": implementation_status,
        "acceptance_status": acceptance_status,
        "availability_status": availability_status,
        "selectable": availability_status == "available",
        "requires_configuration": requires_configuration,
        "required_permissions": required_permissions or ["school.read"],
        "runtime_modules": runtime_modules or ["school"],
        "api_prefixes": api_prefixes or [],
    }


EDUCATION_MODULES: tuple[dict[str, Any], ...] = (
    # A. Institution Administration
    _edu_mod(
        "edu.institution_profile",
        "Institution Profile & Governance",
        "institution_admin",
        "Core institution profile, legal/branding metadata, timezone, currency, and multi-tenant governance.",
        mandatory=True,
        recommended=True,
        requires_configuration=True,
        required_permissions=["customer-admin.read"],
        runtime_modules=["customer-admin"],
        api_prefixes=["/api/v1/workspace/organization", "/api/v1/workspace/setup"],
        nav_label="Institution Setup",
    ),
    _edu_mod(
        "edu.campus_branch_setup",
        "Campus & Branch Setup",
        "institution_admin",
        "Manage multi-campus or branch locations with branch-scoped staff access and database isolation.",
        dependencies=["edu.institution_profile"],
        mandatory=False,
        recommended=True,
        required_permissions=["customer-admin.read"],
        runtime_modules=["customer-admin"],
        api_prefixes=["/api/v1/branches"],
        nav_label="Campuses & Branches",
    ),
    _edu_mod(
        "edu.academic_structure",
        "Academic Calendar, Years & Terms/Semesters",
        "institution_admin",
        "Configure academic years, school terms, college intakes, or university semesters.",
        dependencies=["edu.institution_profile"],
        mandatory=True,
        recommended=True,
        requires_configuration=True,
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/education/academic-years", "/api/v1/education/semesters"],
        nav_label="Academic Calendar",
    ),
    _edu_mod(
        "edu.roles_permissions",
        "Roles, Permissions & Access Control",
        "institution_admin",
        "Organization role matrix, per-user permission overrides, and MFA enforcement.",
        dependencies=["edu.institution_profile"],
        mandatory=True,
        recommended=True,
        required_permissions=["customer-admin.read"],
        runtime_modules=["customer-admin"],
        api_prefixes=["/api/v1/members", "/api/v1/invitations", "/api/v1/workspace/permissions"],
        nav_label="Roles & Access",
    ),
    _edu_mod(
        "edu.system_audit",
        "Institution Settings & Audit Trail",
        "institution_admin",
        "Immutable tenant audit logs and institutional compliance configuration.",
        dependencies=["edu.institution_profile"],
        mandatory=True,
        recommended=True,
        required_permissions=["customer-admin.read"],
        runtime_modules=["customer-admin"],
        api_prefixes=["/api/v1/workspace/audit"],
        nav_label="Settings & Audit",
    ),
    # B. Admissions and Enrolment
    _edu_mod(
        "edu.admissions",
        "Admissions & Applications Workflow",
        "admissions_enrolment",
        "Capture learner/student applications, review admissions decisions, and manage waitlists.",
        dependencies=["edu.institution_profile", "edu.student_records"],
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/admissions", "/api/v1/education/admissions"],
        nav_label="Admissions",
    ),
    _edu_mod(
        "edu.applicant_verification",
        "Applicant Document Verification & Safeguarding",
        "admissions_enrolment",
        "Review applicant birth certificates, academic credentials, and safeguarding checks.",
        dependencies=["edu.admissions"],
        required_permissions=["school.read"],
        runtime_modules=["school", "documents"],
        api_prefixes=["/api/v1/education/admission-documents"],
        nav_label="Document Verification",
    ),
    _edu_mod(
        "edu.student_enrolment",
        "Student Enrolment & Admission Conversion",
        "admissions_enrolment",
        "Convert approved applicants into active student/learner records with admission numbers.",
        dependencies=["edu.admissions", "edu.student_records"],
        required_permissions=["school.create"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/learners"],
        nav_label="Enrolment",
    ),
    _edu_mod(
        "edu.class_programme_placement",
        "Class, Stream & Programme Placement",
        "admissions_enrolment",
        "Assign enrolled learners to grades/streams or allocate students to programme cohorts.",
        dependencies=["edu.student_enrolment", "edu.academic_structure"],
        required_permissions=["school.update"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/learners"],
        nav_label="Class & Cohort Placement",
    ),
    # C. Student Management
    _edu_mod(
        "edu.student_records",
        "Student & Learner Profiles",
        "student_management",
        "Central student/learner registry, statuses, curriculum links, and account linking.",
        dependencies=["edu.institution_profile"],
        recommended=True,
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/education/students", "/api/v1/school/learners"],
        nav_label="Student Directory",
    ),
    _edu_mod(
        "edu.guardian_records",
        "Parent & Guardian Links",
        "student_management",
        "Maintain guardian contacts, relationship links, and parent portal access mappings.",
        dependencies=["edu.student_records"],
        institution_types=SCHOOL_TYPES,
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/guardians"],
        nav_label="Parents & Guardians",
    ),
    _edu_mod(
        "edu.student_promotions",
        "Promotions & Academic Progression",
        "student_management",
        "Bulk class/grade promotions and level-to-level academic progression approvals.",
        dependencies=["edu.student_records", "edu.academic_structure"],
        required_permissions=["school.update"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/promotions", "/api/v1/education/progression"],
        nav_label="Promotions & Progression",
    ),
    _edu_mod(
        "edu.student_transfers",
        "Inter-Institution Transfers & Leaving Certificates",
        "student_management",
        "Structured transfer-in/out workflow and official leaving certificate issuance.",
        dependencies=["edu.student_records"],
        recommended=False,
        implementation_status="partial",
        acceptance_status="pending_acceptance",
        availability_status="unavailable",
        required_permissions=["school.update"],
        runtime_modules=["school"],
        nav_label="Student Transfers (Planned)",
    ),
    _edu_mod(
        "edu.student_clearance",
        "Student & Departmental Clearance",
        "student_management",
        "Multi-department and finance clearance workflows prior to exit or graduation.",
        dependencies=["edu.student_records"],
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/education/clearances"],
        nav_label="Student Clearances",
    ),
    # D. Academic Management
    _edu_mod(
        "edu.classes_streams_subjects",
        "Classes, Streams & Subjects",
        "academic_management",
        "Manage school grades, class streams, subjects, and curriculum nodes.",
        dependencies=["edu.academic_structure"],
        institution_types=SCHOOL_TYPES,
        requires_configuration=True,
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/classes", "/api/v1/school/subjects", "/api/v1/school/curriculum"],
        nav_label="Classes & Subjects",
    ),
    _edu_mod(
        "edu.faculties_departments_programmes",
        "Faculties, Departments & Programmes",
        "academic_management",
        "Configure academic departments, degree/diploma/certificate programmes, and curricula.",
        dependencies=["edu.academic_structure"],
        institution_types=TERTIARY_TYPES,
        requires_configuration=True,
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/education/departments", "/api/v1/education/programmes", "/api/v1/education/curricula"],
        nav_label="Departments & Programmes",
    ),
    _edu_mod(
        "edu.units_prerequisites_lecturers",
        "Courses, Units, Prerequisites & Lecturer Allocation",
        "academic_management",
        "Define course units, credit values, prerequisite chains, and semester lecturer/trainer assignments.",
        dependencies=["edu.faculties_departments_programmes"],
        institution_types=TERTIARY_TYPES,
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/education/units", "/api/v1/education/lecturer-assignments"],
        nav_label="Units & Lecturers",
    ),
    _edu_mod(
        "edu.academic_timetabling",
        "Master Class & Teaching Timetables",
        "academic_management",
        "Automated weekly lesson and lecture timetable clash detection and room scheduling.",
        dependencies=["edu.academic_structure"],
        recommended=False,
        implementation_status="not_implemented",
        acceptance_status="not_implemented",
        availability_status="unavailable",
        required_permissions=["school.read"],
        runtime_modules=["school"],
        nav_label="Timetabling (Planned)",
    ),
    _edu_mod(
        "edu.attendance",
        "Class & Session Attendance Tracking",
        "academic_management",
        "Daily class roll-call and university/college unit attendance sessions with exam eligibility checks.",
        dependencies=["edu.academic_structure", "edu.student_records"],
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/attendance", "/api/v1/education/attendance-sessions"],
        nav_label="Attendance",
    ),
    # E. Teaching and Learning
    _edu_mod(
        "edu.teacher_portal",
        "Teacher, Trainer & Lecturer Portal",
        "teaching_learning",
        "Instructor view of assigned classes/units, attendance sessions, and marks entry.",
        dependencies=["edu.academic_structure", "edu.student_records"],
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/teacher"],
        nav_label="Instructor Portal",
    ),
    _edu_mod(
        "edu.learning_materials",
        "Learning Resources & Course Materials",
        "teaching_learning",
        "Structured digital syllabus repository and study material distribution.",
        dependencies=["edu.teacher_portal"],
        recommended=False,
        implementation_status="not_implemented",
        acceptance_status="not_implemented",
        availability_status="unavailable",
        required_permissions=["school.read"],
        runtime_modules=["school", "documents"],
        nav_label="Learning Materials (Planned)",
    ),
    _edu_mod(
        "edu.assignments",
        "Assignments & Coursework Submissions",
        "teaching_learning",
        "Assignment distribution, student submissions, and rubric grading.",
        dependencies=["edu.teacher_portal"],
        recommended=False,
        implementation_status="not_implemented",
        acceptance_status="not_implemented",
        availability_status="unavailable",
        required_permissions=["school.read"],
        runtime_modules=["school"],
        nav_label="Assignments (Planned)",
    ),
    # F. Examinations and Results
    _edu_mod(
        "edu.examinations",
        "Examinations, Eligibility & Exam Timetables",
        "examinations_results",
        "Create examinations, enforce attendance eligibility, register candidates, and schedule exam seating.",
        dependencies=["edu.academic_structure", "edu.student_records"],
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/education/examinations", "/api/v1/school/exam-timetables", "/api/v1/school/exam-sessions"],
        nav_label="Examinations",
    ),
    _edu_mod(
        "edu.marks_moderation",
        "Assessments, Marks Entry & Moderation",
        "examinations_results",
        "Capture assessment scores, enforce maker-checker moderation, and lock/approve mark sheets.",
        dependencies=["edu.examinations"],
        required_permissions=["school.update"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/assessments", "/api/v1/school/grade-bands"],
        nav_label="Marks & Moderation",
    ),
    _edu_mod(
        "edu.results_publishing",
        "Results Publishing, Rankings & Report Cards",
        "examinations_results",
        "Publish verified results, compute class/cohort rankings, and generate approved report cards.",
        dependencies=["edu.marks_moderation"],
        required_permissions=["school.read"],
        runtime_modules=["school", "reports"],
        api_prefixes=["/api/v1/school/rankings", "/api/v1/school/report-cards", "/api/v1/school/advanced/ranking-config"],
        nav_label="Results & Report Cards",
    ),
    _edu_mod(
        "edu.transcripts",
        "Official Academic Transcripts & Verification",
        "examinations_results",
        "Generate tamper-evident signed transcripts with serial verification and PDF downloads.",
        dependencies=["edu.results_publishing", "edu.student_records"],
        required_permissions=["school.read"],
        runtime_modules=["school", "documents"],
        api_prefixes=["/api/v1/school/transcripts", "/api/v1/education/transcripts", "/api/v1/education/students/me/transcripts"],
        nav_label="Transcripts",
    ),
    # G. Finance and Payments
    _edu_mod(
        "edu.fee_structures",
        "Fee Structures & Approval Governance",
        "finance_payments",
        "Define programme/grade fee structures with draft, submit, and approver sign-off.",
        dependencies=["edu.institution_profile", "edu.student_records"],
        requires_configuration=True,
        required_permissions=["finance.read"],
        runtime_modules=["school", "finance", "billing"],
        api_prefixes=["/api/v1/education/finance/fee-structures"],
        nav_label="Fee Structures",
    ),
    _edu_mod(
        "edu.student_billing",
        "Student Fee Billing, Charges & Scholarships",
        "finance_payments",
        "Generate student invoices, fee charges, adjustments/waivers, and financial assistance credits.",
        dependencies=["edu.fee_structures", "edu.student_records"],
        required_permissions=["billing.read"],
        runtime_modules=["school", "finance", "billing"],
        api_prefixes=[
            "/api/v1/education/finance/billing",
            "/api/v1/education/finance/invoices",
            "/api/v1/school/fees/charges",
            "/api/v1/school/fees/financial-assistance",
            "/api/v1/school/fees/adjustments",
        ],
        nav_label="Student Billing & Waivers",
    ),
    _edu_mod(
        "edu.fee_payments",
        "Fee Collection, M-Pesa STK Push & Receipts",
        "finance_payments",
        "Record fee payments, verify bank/cash deposits, initiate M-Pesa STK pushes, and issue receipts.",
        dependencies=["edu.student_billing"],
        required_permissions=["billing.read"],
        runtime_modules=["school", "finance", "billing"],
        api_prefixes=["/api/v1/education/finance/payments", "/api/v1/school/fees/payments", "/api/v1/school/fees/refunds"],
        nav_label="Fee Payments & Receipts",
    ),
    _edu_mod(
        "edu.finance_ledger_reconciliation",
        "General Ledger Posting & Bank Reconciliation",
        "finance_payments",
        "Post verified education fees to the OneCore GL, match bank statements, and view learner fee statements.",
        dependencies=["edu.fee_payments"],
        required_permissions=["finance.read"],
        runtime_modules=["school", "finance", "billing"],
        api_prefixes=["/api/v1/education/finance/reports", "/api/v1/school/reconciliation"],
        nav_label="Fee Reconciliation & Ledger",
    ),
    # H. Parent and Guardian Services
    _edu_mod(
        "edu.parent_portal",
        "Parent & Guardian Portal",
        "parent_guardian",
        "Guardian self-service view of linked learners' attendance, report cards, and fee balances.",
        dependencies=["edu.student_records", "edu.guardian_records"],
        institution_types=SCHOOL_TYPES,
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/guardian"],
        nav_label="Parent Portal",
    ),
    _edu_mod(
        "edu.parent_notifications",
        "Parent Notices & SMS/Email Alerts",
        "parent_guardian",
        "Trackable fee, attendance, and academic alerts dispatched to linked guardians.",
        dependencies=["edu.parent_portal"],
        institution_types=SCHOOL_TYPES,
        required_permissions=["school.read"],
        runtime_modules=["school", "workflows"],
        api_prefixes=["/api/v1/school/notifications"],
        nav_label="Parent Alerts",
    ),
    # I. Student Services
    _edu_mod(
        "edu.student_portal",
        "Student Self-Service Portal",
        "student_services",
        "Authenticated student dashboard for profile, registered units, fee statements, results, and transcripts.",
        dependencies=["edu.student_records", "edu.roles_permissions"],
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/education/students/me", "/api/v1/education/finance/students/me"],
        nav_label="Student Portal",
    ),
    _edu_mod(
        "edu.student_service_requests",
        "Student Service Requests & Registry Helpdesk",
        "student_services",
        "Trackable student administrative requests routed to academic departments with SLA resolution.",
        dependencies=["edu.student_portal"],
        required_permissions=["school.read"],
        runtime_modules=["school", "workflows"],
        api_prefixes=["/api/v1/education/service-requests", "/api/v1/education/students/me/service-requests"],
        nav_label="Student Service Desk",
    ),
    # J. Registrar and Academic Office
    _edu_mod(
        "edu.registrar_records",
        "Registrar & Academic Governance Office",
        "registrar_office",
        "Central academic registry oversight for progression rules, clearances, and academic compliance.",
        dependencies=["edu.academic_structure", "edu.student_records"],
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/education/clearances"],
        nav_label="Registrar Office",
    ),
    _edu_mod(
        "edu.graduation_management",
        "Graduation Eligibility, Applications & Awards",
        "registrar_office",
        "Evaluate credit/clearance eligibility, process graduation applications, and record award approvals.",
        dependencies=["edu.student_promotions", "edu.student_clearance", "edu.results_publishing"],
        institution_types=TERTIARY_TYPES,
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/education/graduation-applications"],
        nav_label="Graduation & Awards",
    ),
    # K. College and TVET Services
    _edu_mod(
        "edu.tvet_competency_assessment",
        "TVET Competency & Curriculum Nodes",
        "college_tvet_services",
        "Competency-based education and training (CBET) curriculum nodes and modular skill assessments.",
        dependencies=["edu.faculties_departments_programmes"],
        institution_types=VOCATIONAL_TYPES,
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/school/competencies", "/api/v1/school/curriculum/nodes"],
        nav_label="Competency Assessment",
    ),
    _edu_mod(
        "edu.industrial_attachment",
        "Industrial Attachment & Trade Placement",
        "college_tvet_services",
        "Manage industry partner placements, logbooks, and supervisor evaluations.",
        dependencies=["edu.student_records", "edu.faculties_departments_programmes"],
        recommended=False,
        institution_types=VOCATIONAL_TYPES,
        implementation_status="not_implemented",
        acceptance_status="not_implemented",
        availability_status="unavailable",
        required_permissions=["school.read"],
        runtime_modules=["school"],
        nav_label="Industrial Attachment (Planned)",
    ),
    # L. University Services
    _edu_mod(
        "edu.course_registration",
        "Semester Course & Unit Registration",
        "university_services",
        "Student semester registration with curriculum credit and prerequisite validation.",
        dependencies=["edu.units_prerequisites_lecturers", "edu.student_records"],
        institution_types=HIGHER_ED_TYPES,
        required_permissions=["school.read"],
        runtime_modules=["school"],
        api_prefixes=["/api/v1/education/course-registrations"],
        nav_label="Course Registration",
    ),
    _edu_mod(
        "edu.gpa_credit_engine",
        "GPA, Credit Load & Academic Standing",
        "university_services",
        "Credit accumulation, GPA evaluation, and verified university academic transcript integrity.",
        dependencies=["edu.results_publishing", "edu.course_registration"],
        institution_types=["university", "custom"],
        required_permissions=["school.read"],
        runtime_modules=["school", "reports"],
        api_prefixes=["/api/v1/education/examinations/results"],
        nav_label="GPA & Credits",
    ),
    _edu_mod(
        "edu.research_supervision",
        "Thesis & Postgraduate Research Supervision",
        "university_services",
        "Supervisor allocation, proposal defence tracking, and thesis milestones.",
        dependencies=["edu.faculties_departments_programmes"],
        recommended=False,
        institution_types=["university"],
        implementation_status="not_implemented",
        acceptance_status="not_implemented",
        availability_status="unavailable",
        required_permissions=["school.read"],
        runtime_modules=["school"],
        nav_label="Research Supervision (Planned)",
    ),
    # M. Library and Campus Services
    _edu_mod(
        "edu.library_management",
        "Library Catalogue, Lending & Returns",
        "library_campus",
        "Library book inventory, ISBN cataloguing, borrowing limits, and overdue fines.",
        dependencies=["edu.institution_profile", "edu.student_records"],
        recommended=False,
        implementation_status="not_implemented",
        acceptance_status="not_implemented",
        availability_status="unavailable",
        required_permissions=["school.read"],
        runtime_modules=["school"],
        nav_label="Library (Planned)",
    ),
    _edu_mod(
        "edu.hostel_transport",
        "Hostel, Boarding & Transport Services",
        "library_campus",
        "Dormitory/hostel room allocation and school bus route assignments.",
        dependencies=["edu.institution_profile", "edu.student_records"],
        recommended=False,
        implementation_status="not_implemented",
        acceptance_status="not_implemented",
        availability_status="unavailable",
        required_permissions=["school.read"],
        runtime_modules=["school"],
        nav_label="Hostel & Transport (Planned)",
    ),
    # N. Staff and Human Resources
    _edu_mod(
        "edu.staff_profiles",
        "Academic & Non-Teaching Staff Directory",
        "staff_hr",
        "Manage teaching and administrative staff profiles, roles, and campus assignments.",
        dependencies=["edu.institution_profile"],
        required_permissions=["hr.read"],
        runtime_modules=["school", "hr"],
        api_prefixes=["/api/v1/school/staff", "/api/v1/hr/employees"],
        nav_label="Staff Directory",
    ),
    _edu_mod(
        "edu.hr_leave_payroll",
        "Staff Leave & Institutional Payroll",
        "staff_hr",
        "Staff leave entitlements, payroll runs, statutory deductions, and GL accounting integration.",
        dependencies=["edu.staff_profiles", "edu.finance_ledger_reconciliation"],
        recommended=False,
        required_permissions=["hr.read", "finance.read"],
        runtime_modules=["hr", "finance"],
        api_prefixes=["/api/v1/hr/leave", "/api/v1/payroll"],
        nav_label="Leave & Payroll",
    ),
    # O. Communication and Reporting
    _edu_mod(
        "edu.institution_notifications",
        "Institution Notices & Delivery Receipts",
        "communication_reporting",
        "Publish official notices to staff, students, and parents with auditable delivery receipts.",
        dependencies=["edu.institution_profile"],
        required_permissions=["school.read"],
        runtime_modules=["school", "workflows"],
        api_prefixes=["/api/v1/school/notifications", "/api/v1/workflows"],
        nav_label="Notices & Comms",
    ),
    _edu_mod(
        "edu.education_analytics_reports",
        "Executive Dashboards & Institutional Reports",
        "communication_reporting",
        "Enrolment analytics, academic performance dashboards, fee collection summaries, and PDF exports.",
        dependencies=["edu.institution_profile"],
        required_permissions=["reports.read"],
        runtime_modules=["school", "reports", "documents"],
        api_prefixes=["/api/v1/school/dashboard", "/api/v1/reports", "/api/v1/bi"],
        nav_label="Reports & Analytics",
    ),
)

EDUCATION_MODULE_BY_KEY: dict[str, dict[str, Any]] = {m["key"]: m for m in EDUCATION_MODULES}
EDUCATION_GROUP_BY_KEY: dict[str, dict[str, Any]] = {g["key"]: g for g in EDUCATION_MODULE_GROUPS}
MANDATORY_EDUCATION_MODULES: frozenset[str] = frozenset(
    m["key"] for m in EDUCATION_MODULES if m["mandatory"]
)
AVAILABLE_EDUCATION_MODULES: frozenset[str] = frozenset(
    m["key"] for m in EDUCATION_MODULES if m["availability_status"] == "available"
)


# ---------------------------------------------------------------------------
# 4. Default Service Packages (Section 4 Step 4)
# ---------------------------------------------------------------------------

SERVICE_PACKAGE_DEFAULTS: tuple[dict[str, Any], ...] = (
    {
        "package_code": "basic",
        "name": "Basic",
        "description": "Essential institutional administration, student directory, attendance, and core reporting.",
        "product_key": "onecore-education",
        "included_modules": [
            "edu.institution_profile",
            "edu.academic_structure",
            "edu.roles_permissions",
            "edu.system_audit",
            "edu.student_records",
            "edu.classes_streams_subjects",
            "edu.faculties_departments_programmes",
            "edu.attendance",
            "edu.institution_notifications",
            "edu.education_analytics_reports",
        ],
        "permitted_modules": [
            "edu.institution_profile",
            "edu.campus_branch_setup",
            "edu.academic_structure",
            "edu.roles_permissions",
            "edu.system_audit",
            "edu.admissions",
            "edu.student_enrolment",
            "edu.class_programme_placement",
            "edu.student_records",
            "edu.guardian_records",
            "edu.classes_streams_subjects",
            "edu.faculties_departments_programmes",
            "edu.attendance",
            "edu.teacher_portal",
            "edu.examinations",
            "edu.marks_moderation",
            "edu.results_publishing",
            "edu.institution_notifications",
            "edu.education_analytics_reports",
        ],
        "max_users": 25,
        "max_students": 350,
        "storage_limit_gb": 10,
        "support_level": "standard",
        "subscription_term_months": 12,
    },
    {
        "package_code": "standard",
        "name": "Standard",
        "description": "Complete academic lifecycle, admissions, examinations, report cards, student fees, and portals.",
        "product_key": "onecore-education",
        "included_modules": [
            "edu.institution_profile",
            "edu.campus_branch_setup",
            "edu.academic_structure",
            "edu.roles_permissions",
            "edu.system_audit",
            "edu.admissions",
            "edu.applicant_verification",
            "edu.student_enrolment",
            "edu.class_programme_placement",
            "edu.student_records",
            "edu.guardian_records",
            "edu.student_promotions",
            "edu.classes_streams_subjects",
            "edu.faculties_departments_programmes",
            "edu.attendance",
            "edu.teacher_portal",
            "edu.examinations",
            "edu.marks_moderation",
            "edu.results_publishing",
            "edu.fee_structures",
            "edu.student_billing",
            "edu.fee_payments",
            "edu.finance_ledger_reconciliation",
            "edu.parent_portal",
            "edu.student_portal",
            "edu.institution_notifications",
            "edu.education_analytics_reports",
        ],
        "permitted_modules": sorted(AVAILABLE_EDUCATION_MODULES - {"edu.hr_leave_payroll"}),
        "max_users": 100,
        "max_students": 1500,
        "storage_limit_gb": 50,
        "support_level": "priority",
        "subscription_term_months": 12,
    },
    {
        "package_code": "professional",
        "name": "Professional",
        "description": "Multi-campus academics, transcripts, registrar governance, staff directory, and full financial suite.",
        "product_key": "onecore-education",
        "included_modules": sorted(AVAILABLE_EDUCATION_MODULES - {"edu.hr_leave_payroll"}),
        "permitted_modules": sorted(AVAILABLE_EDUCATION_MODULES),
        "max_users": 300,
        "max_students": 5000,
        "storage_limit_gb": 200,
        "support_level": "priority",
        "subscription_term_months": 12,
    },
    {
        "package_code": "enterprise",
        "name": "Enterprise",
        "description": "Full multi-campus University, TVET, or School Group suite with HR, payroll, graduation, and dedicated support.",
        "product_key": "onecore-education",
        "included_modules": sorted(AVAILABLE_EDUCATION_MODULES),
        "permitted_modules": ["*"],
        "max_users": None,
        "max_students": None,
        "storage_limit_gb": 1000,
        "support_level": "dedicated",
        "subscription_term_months": 12,
    },
    {
        "package_code": "custom",
        "name": "Custom",
        "description": "Superadmin-tailored module selection, user limits, storage allocation, and custom terms.",
        "product_key": "onecore-education",
        "included_modules": sorted(MANDATORY_EDUCATION_MODULES),
        "permitted_modules": ["*"],
        "max_users": 250,
        "max_students": 3000,
        "storage_limit_gb": 100,
        "support_level": "custom",
        "subscription_term_months": 12,
    },
    {
        "package_code": "healthcare-basic",
        "name": "Healthcare Basic",
        "description": "Patient administration, clinical workflows, billing, and core inventory.",
        "product_key": "onecore-healthcare",
        "included_modules": ["hospital", "billing", "inventory"],
        "permitted_modules": ["hospital", "billing", "inventory"],
        "max_users": 25,
        "max_students": None,
        "storage_limit_gb": 10,
        "support_level": "standard",
        "subscription_term_months": 12,
    },
    {
        "package_code": "healthcare-standard",
        "name": "Healthcare Standard",
        "description": "Hospital, pharmacy, laboratory, billing, and inventory workflows.",
        "product_key": "onecore-healthcare",
        "included_modules": ["hospital", "billing", "inventory"],
        "permitted_modules": ["hospital", "pharmacy", "laboratory", "billing", "inventory"],
        "max_users": 100,
        "max_students": None,
        "storage_limit_gb": 50,
        "support_level": "priority",
        "subscription_term_months": 12,
    },
    {
        "package_code": "healthcare-enterprise",
        "name": "Healthcare Enterprise",
        "description": "All supported Healthcare modules with dedicated support and configurable limits.",
        "product_key": "onecore-healthcare",
        "included_modules": ["hospital", "pharmacy", "laboratory", "billing", "inventory"],
        "permitted_modules": ["*"],
        "max_users": None,
        "max_students": None,
        "storage_limit_gb": 1000,
        "support_level": "dedicated",
        "subscription_term_months": 12,
    },
)

SERVICE_PACKAGE_BY_CODE: dict[str, dict[str, Any]] = {
    pkg["package_code"]: pkg for pkg in SERVICE_PACKAGE_DEFAULTS
}


# ---------------------------------------------------------------------------
# 5. Dependency & Activation Validation Engine (Section 6)
# ---------------------------------------------------------------------------


@dataclass
class ModuleValidationResult:
    valid: bool
    normalized_modules: list[str]
    resolved_modules: list[str]
    mandatory_modules: list[str]
    unknown_modules: list[str]
    unavailable_modules: list[dict[str, str]]
    package_disallowed_modules: list[str]
    missing_mandatory_modules: list[dict[str, str]]
    dependency_errors: list[dict[str, Any]]
    warnings: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "normalized_modules": self.normalized_modules,
            "resolved_modules": self.resolved_modules,
            "mandatory_modules": self.mandatory_modules,
            "unknown_modules": self.unknown_modules,
            "unavailable_modules": self.unavailable_modules,
            "package_disallowed_modules": self.package_disallowed_modules,
            "missing_mandatory_modules": self.missing_mandatory_modules,
            "dependency_errors": self.dependency_errors,
            "warnings": self.warnings,
            "runtime_modules": derive_runtime_modules(self.resolved_modules),
        }


def _collect_transitive_dependencies(module_key: str, seen: set[str] | None = None) -> list[str]:
    if seen is None:
        seen = set()
    mod = EDUCATION_MODULE_BY_KEY.get(module_key)
    if not mod:
        return []
    ordered: list[str] = []
    for dep in mod["dependencies"]:
        if dep not in seen:
            seen.add(dep)
            ordered.extend(_collect_transitive_dependencies(dep, seen))
            ordered.append(dep)
    return ordered


def resolve_module_selection_with_dependencies(
    selected_modules: list[str] | set[str],
    *,
    institution_type: str | None = None,
    include_mandatory: bool = True,
) -> list[str]:
    """Expand a requested set of Education modules to include required dependencies and mandatory modules."""
    chosen: set[str] = set()
    if include_mandatory:
        chosen.update(MANDATORY_EDUCATION_MODULES)
    for key in selected_modules:
        norm = str(key).strip().lower()
        mod = EDUCATION_MODULE_BY_KEY.get(norm)
        if not mod or mod["availability_status"] != "available":
            continue
        chosen.add(norm)
        for dep in _collect_transitive_dependencies(norm):
            dep_mod = EDUCATION_MODULE_BY_KEY.get(dep)
            if dep_mod and dep_mod["availability_status"] == "available":
                chosen.add(dep)
    if institution_type == "university" and "edu.university" in EDUCATION_MODULE_BY_KEY:
        chosen.add("edu.university")
    return sorted(chosen)


def validate_education_module_selection(
    selected_modules: list[str] | set[str],
    *,
    institution_type: str | None = None,
    permitted_modules: list[str] | set[str] | None = None,
) -> ModuleValidationResult:
    """Strictly validate Education module selection without silently bypassing missing dependencies."""
    normalized = sorted({str(item).strip().lower() for item in selected_modules if str(item).strip()})
    selected_set = set(normalized)

    unknown_modules = [key for key in normalized if key not in EDUCATION_MODULE_BY_KEY]
    unavailable_modules: list[dict[str, str]] = []
    for key in normalized:
        mod = EDUCATION_MODULE_BY_KEY.get(key)
        if mod and mod["availability_status"] != "available":
            unavailable_modules.append({
                "module": key,
                "name": mod["name"],
                "availability_status": mod["availability_status"],
                "implementation_status": mod["implementation_status"],
                "reason": (
                    f"{mod['name']} is currently {mod['availability_status']} "
                    f"({mod['implementation_status'].replace('_', ' ')}) and cannot be activated yet."
                ),
            })

    package_disallowed: list[str] = []
    if permitted_modules is not None:
        permitted_set = set(permitted_modules)
        if "*" not in permitted_set:
            package_disallowed = [
                key for key in normalized
                if key in EDUCATION_MODULE_BY_KEY and key not in permitted_set
            ]

    missing_mandatory: list[dict[str, str]] = []
    for m_key in sorted(MANDATORY_EDUCATION_MODULES):
        if m_key not in selected_set:
            mod = EDUCATION_MODULE_BY_KEY[m_key]
            missing_mandatory.append({
                "module": m_key,
                "name": mod["name"],
                "reason": f"{mod['name']} is a mandatory OneCore Education foundation module and cannot be disabled.",
            })

    dependency_errors: list[dict[str, Any]] = []
    for key in normalized:
        mod = EDUCATION_MODULE_BY_KEY.get(key)
        if not mod or mod["availability_status"] != "available":
            continue
        direct_missing = [dep for dep in mod["dependencies"] if dep not in selected_set]
        if direct_missing:
            missing_names = [
                EDUCATION_MODULE_BY_KEY[d]["name"] if d in EDUCATION_MODULE_BY_KEY else d
                for d in direct_missing
            ]
            dependency_errors.append({
                "module": key,
                "module_name": mod["name"],
                "missing_dependencies": direct_missing,
                "missing_dependency_names": missing_names,
                "reason": f"{mod['name']} requires {', '.join(missing_names)} to be enabled first.",
            })

    warnings: list[str] = []
    if institution_type and institution_type in INSTITUTION_TYPE_BY_KEY:
        for key in normalized:
            mod = EDUCATION_MODULE_BY_KEY.get(key)
            if mod and institution_type not in mod["institution_types"]:
                inst_name = INSTITUTION_TYPE_BY_KEY[institution_type]["name"]
                warnings.append(
                    f"{mod['name']} is typically used by other institution types rather than {inst_name}."
                )

    resolved = resolve_module_selection_with_dependencies(normalized, institution_type=institution_type)
    valid = (
        not unknown_modules
        and not unavailable_modules
        and not package_disallowed
        and not missing_mandatory
        and not dependency_errors
    )
    return ModuleValidationResult(
        valid=valid,
        normalized_modules=normalized,
        resolved_modules=resolved,
        mandatory_modules=sorted(MANDATORY_EDUCATION_MODULES),
        unknown_modules=unknown_modules,
        unavailable_modules=unavailable_modules,
        package_disallowed_modules=package_disallowed,
        missing_mandatory_modules=missing_mandatory,
        dependency_errors=dependency_errors,
        warnings=warnings,
    )


def validate_module_deactivation(current_modules: list[str] | set[str], target_module: str) -> dict[str, Any]:
    """Explain why a module cannot be deactivated if mandatory or required by active dependents."""
    target = (target_module or "").strip().lower()
    mod = EDUCATION_MODULE_BY_KEY.get(target)
    if not mod:
        return {"can_deactivate": False, "reason": f"Unknown module '{target}'."}
    if mod["mandatory"]:
        return {
            "can_deactivate": False,
            "reason": f"{mod['name']} is mandatory for OneCore Education and cannot be disabled.",
            "dependents": [],
        }
    active = {str(m).strip().lower() for m in current_modules}
    dependents = [
        {"key": other["key"], "name": other["name"]}
        for other in EDUCATION_MODULES
        if other["key"] in active and other["key"] != target and target in other["dependencies"]
    ]
    if dependents:
        dep_names = ", ".join(item["name"] for item in dependents)
        return {
            "can_deactivate": False,
            "reason": f"{mod['name']} cannot be disabled while active modules depend on it: {dep_names}.",
            "dependents": dependents,
        }
    return {"can_deactivate": True, "reason": "", "dependents": []}


def derive_runtime_modules(edu_modules: list[str] | set[str]) -> list[str]:
    """Map active Education capability keys to OneCore core runtime entitlement modules."""
    runtime: set[str] = {"customer-admin", "school"}
    for key in edu_modules:
        mod = EDUCATION_MODULE_BY_KEY.get(str(key).strip().lower())
        if not mod or mod["availability_status"] != "available":
            continue
        runtime.update(mod.get("runtime_modules", []))
    # Maintain canonical shared dependency consistency: school/hr/billing/finance
    if "school" in runtime:
        runtime.update({"billing", "finance"})
    if "hr" in runtime:
        runtime.add("finance")
    return sorted(runtime)


def _healthcare_dependency_closure(module_key: str, seen: set[str] | None = None) -> set[str]:
    visited = seen if seen is not None else set()
    if module_key in visited or module_key not in HEALTHCARE_MODULE_KEYS:
        return set()
    visited.add(module_key)
    dependencies = set(MODULE_BY_KEY[module_key]["dependencies"])
    for dependency in list(dependencies):
        dependencies.update(_healthcare_dependency_closure(dependency, visited))
    return dependencies


def healthcare_mandatory_modules(institution_type: str) -> list[str]:
    roots = HEALTHCARE_MANDATORY_BY_INSTITUTION_TYPE.get(institution_type, ())
    selected = set(roots)
    for root in roots:
        selected.update(_healthcare_dependency_closure(root))
    return sorted(selected)


def resolve_healthcare_module_selection(
    selected_modules: list[str] | set[str],
    *,
    institution_type: str,
    include_mandatory: bool = True,
) -> list[str]:
    selected = {
        str(item).strip().lower()
        for item in selected_modules
        if str(item).strip().lower() in HEALTHCARE_MODULE_KEYS
    }
    if include_mandatory:
        selected.update(healthcare_mandatory_modules(institution_type))
    for module_key in list(selected):
        selected.update(_healthcare_dependency_closure(module_key))
    return sorted(selected)


def healthcare_runtime_modules(modules: list[str] | set[str]) -> list[str]:
    return sorted({*modules, "customer-admin"})


def validate_healthcare_module_selection(
    selected_modules: list[str] | set[str],
    *,
    institution_type: str,
    permitted_modules: list[str] | set[str] | None = None,
) -> dict[str, Any]:
    normalized = sorted({str(item).strip().lower() for item in selected_modules if str(item).strip()})
    selected = set(normalized)
    mandatory = healthcare_mandatory_modules(institution_type)
    unknown = sorted(selected - HEALTHCARE_MODULE_KEYS)
    package_allowed = set(permitted_modules or [])
    package_disallowed = (
        sorted(selected - package_allowed)
        if permitted_modules is not None and "*" not in package_allowed
        else []
    )
    missing_mandatory = [
        {
            "module": module_key,
            "name": HEALTHCARE_MODULE_BY_KEY[module_key]["name"],
            "reason": f"{HEALTHCARE_MODULE_BY_KEY[module_key]['name']} is required for {institution_type}.",
        }
        for module_key in mandatory
        if module_key not in selected
    ]
    dependency_errors = []
    for module_key in sorted(selected & HEALTHCARE_MODULE_KEYS):
        missing = sorted(set(MODULE_BY_KEY[module_key]["dependencies"]) - selected)
        if missing:
            dependency_errors.append(
                {
                    "module": module_key,
                    "module_name": MODULE_BY_KEY[module_key]["name"],
                    "missing_dependencies": missing,
                    "missing_dependency_names": [MODULE_BY_KEY[key]["name"] for key in missing],
                    "reason": (
                        f"{MODULE_BY_KEY[module_key]['name']} requires "
                        f"{', '.join(MODULE_BY_KEY[key]['name'] for key in missing)}."
                    ),
                }
            )
    return {
        "valid": not (unknown or package_disallowed or missing_mandatory or dependency_errors),
        "normalized_modules": normalized,
        "resolved_modules": resolve_healthcare_module_selection(
            normalized, institution_type=institution_type
        ),
        "mandatory_modules": mandatory,
        "unknown_modules": unknown,
        "unavailable_modules": [],
        "package_disallowed_modules": package_disallowed,
        "missing_mandatory_modules": missing_mandatory,
        "dependency_errors": dependency_errors,
        "warnings": [],
        "runtime_modules": healthcare_runtime_modules(
            resolve_healthcare_module_selection(normalized, institution_type=institution_type)
        ),
    }


def validate_healthcare_module_deactivation(
    current_modules: list[str] | set[str], target_module: str, institution_type: str
) -> dict[str, Any]:
    target = target_module.strip().lower()
    if target in healthcare_mandatory_modules(institution_type):
        return {"can_deactivate": False, "reason": f"{target} is required for {institution_type}."}
    dependents = [
        MODULE_BY_KEY[module_key]["name"]
        for module_key in current_modules
        if module_key in HEALTHCARE_MODULE_KEYS
        and module_key != target
        and target in MODULE_BY_KEY[module_key]["dependencies"]
    ]
    if dependents:
        return {
            "can_deactivate": False,
            "reason": f"{target} is required by active modules: {', '.join(dependents)}.",
        }
    return {"can_deactivate": True, "reason": ""}


# ---------------------------------------------------------------------------
# 6. Granular API Path -> Education Sub-Module Mapping (Test 5 Isolation)
# ---------------------------------------------------------------------------

_EDUCATION_PATH_SUBMODULE_RULES: tuple[tuple[str, str], ...] = (
    # Finance & Payments
    ("/api/v1/education/finance/fee-structures", "edu.fee_structures"),
    ("/api/v1/education/finance/billing", "edu.student_billing"),
    ("/api/v1/education/finance/invoices", "edu.student_billing"),
    ("/api/v1/education/finance/payments", "edu.fee_payments"),
    ("/api/v1/education/finance/students/me/payments", "edu.student_portal"),
    ("/api/v1/education/finance/students/me/statement", "edu.student_portal"),
    ("/api/v1/education/finance/students", "edu.fee_payments"),
    ("/api/v1/education/finance/reports", "edu.finance_ledger_reconciliation"),
    ("/api/v1/school/fees/charges", "edu.student_billing"),
    ("/api/v1/school/fees/financial-assistance", "edu.student_billing"),
    ("/api/v1/school/fees/adjustments", "edu.student_billing"),
    ("/api/v1/school/fees/payments", "edu.fee_payments"),
    ("/api/v1/school/fees/refunds", "edu.fee_payments"),
    ("/api/v1/school/fees/learners", "edu.finance_ledger_reconciliation"),
    ("/api/v1/school/reconciliation", "edu.finance_ledger_reconciliation"),
    # Examinations, Results & Transcripts
    ("/api/v1/education/examinations/results", "edu.results_publishing"),
    ("/api/v1/education/examinations/assessments", "edu.marks_moderation"),
    ("/api/v1/education/examinations", "edu.examinations"),
    ("/api/v1/school/exam-timetables", "edu.examinations"),
    ("/api/v1/school/exam-sessions", "edu.examinations"),
    ("/api/v1/school/assessments", "edu.marks_moderation"),
    ("/api/v1/school/grade-bands", "edu.marks_moderation"),
    ("/api/v1/school/rankings", "edu.results_publishing"),
    ("/api/v1/school/advanced/ranking-config", "edu.results_publishing"),
    ("/api/v1/school/report-cards", "edu.results_publishing"),
    ("/api/v1/school/transcripts", "edu.transcripts"),
    ("/api/v1/education/transcripts", "edu.transcripts"),
    ("/api/v1/education/students/me/transcripts", "edu.transcripts"),
    # Student Portal & Lifecycle
    ("/api/v1/education/students/me/service-requests", "edu.student_service_requests"),
    ("/api/v1/education/service-requests", "edu.student_service_requests"),
    ("/api/v1/education/students/me/graduation-applications", "edu.graduation_management"),
    ("/api/v1/education/graduation-applications", "edu.graduation_management"),
    ("/api/v1/education/clearances", "edu.student_clearance"),
    ("/api/v1/education/students/me", "edu.student_portal"),
    ("/api/v1/school/student/portal", "edu.student_portal"),
    # Admissions & Student Records
    ("/api/v1/education/admission-documents", "edu.applicant_verification"),
    ("/api/v1/education/admissions", "edu.admissions"),
    ("/api/v1/school/admissions", "edu.admissions"),
    ("/api/v1/school/guardians", "edu.guardian_records"),
    ("/api/v1/school/guardian", "edu.parent_portal"),
    ("/api/v1/school/promotions", "edu.student_promotions"),
    ("/api/v1/education/progression", "edu.student_promotions"),
    ("/api/v1/education/students", "edu.student_records"),
    ("/api/v1/school/learners", "edu.student_records"),
    # Academic Structure, Courses, Attendance & TVET
    ("/api/v1/education/academic-years", "edu.academic_structure"),
    ("/api/v1/education/semesters", "edu.academic_structure"),
    ("/api/v1/education/departments", "edu.faculties_departments_programmes"),
    ("/api/v1/education/programmes", "edu.faculties_departments_programmes"),
    ("/api/v1/education/curricula", "edu.faculties_departments_programmes"),
    ("/api/v1/education/units", "edu.units_prerequisites_lecturers"),
    ("/api/v1/education/lecturer-assignments", "edu.units_prerequisites_lecturers"),
    ("/api/v1/education/course-registrations", "edu.course_registration"),
    ("/api/v1/education/registrations", "edu.course_registration"),
    ("/api/v1/education/attendance-sessions", "edu.attendance"),
    ("/api/v1/school/attendance", "edu.attendance"),
    ("/api/v1/school/classes", "edu.classes_streams_subjects"),
    ("/api/v1/school/subjects", "edu.classes_streams_subjects"),
    ("/api/v1/school/curriculum", "edu.tvet_competency_assessment"),
    ("/api/v1/school/competencies", "edu.tvet_competency_assessment"),
    ("/api/v1/school/teacher", "edu.teacher_portal"),
    # Staff, Notifications & Dashboard
    ("/api/v1/school/staff", "edu.staff_profiles"),
    ("/api/v1/school/notifications", "edu.institution_notifications"),
    ("/api/v1/school/dashboard", "edu.education_analytics_reports"),
)


def education_submodule_for_request(path: str) -> str | None:
    """Resolve an operational Education/School API route to its granular edu.* module key."""
    clean = (path or "").split("?")[0].rstrip("/")
    if re.fullmatch(r"/api/v1/school/report-cards/\d+/pdf", clean):
        return "edu.student_portal"
    for prefix, edu_key in _EDUCATION_PATH_SUBMODULE_RULES:
        if clean == prefix or clean.startswith(prefix + "/"):
            return edu_key
    return None


# ---------------------------------------------------------------------------
# 7. Tailored Client Navigation & Terminology Helper (Section 9)
# ---------------------------------------------------------------------------


def build_client_product_profile_payload(
    *,
    product_key: str,
    institution_type: str,
    custom_institution_type_name: str,
    enabled_edu_modules: list[str],
    user_role: str,
    effective_runtime_modules: set[str],
) -> dict[str, Any]:
    """Build client dashboard navigation & institution-adapted metadata."""
    canonical_product = resolve_product_key(product_key) or "onecore-education"
    product = PRODUCT_BY_KEY.get(canonical_product, PRODUCT_CATALOG[0])
    enabled_set = set(enabled_edu_modules)

    from app.core.authorization import ROLE_MODULES

    role_lower = (user_role or "").lower()
    role_runtime = ROLE_MODULES.get(role_lower, set())

    if canonical_product == "onecore-healthcare":
        institution = next(
            (item for item in HEALTHCARE_INSTITUTION_TYPES if item["key"] == institution_type),
            HEALTHCARE_INSTITUTION_TYPES[0],
        )
        nav_groups = []
        visible_modules = []
        for group in HEALTHCARE_MODULE_GROUPS:
            items = []
            for mod in HEALTHCARE_MODULES:
                if mod["group"] != group["key"] or mod["key"] not in enabled_set:
                    continue
                runtime_key = mod["key"]
                if runtime_key not in effective_runtime_modules:
                    continue
                if role_lower != "org_admin" and runtime_key not in role_runtime:
                    continue
                entry = {
                    "key": mod["key"],
                    "name": mod["name"],
                    "nav_label": mod["nav_label"],
                    "description": mod["description"],
                    "group": group["key"],
                    "group_name": group["name"],
                    "workspace_path": f"/app/{runtime_key}?section={mod['key']}",
                    "runtime_module": runtime_key,
                    "mandatory": mod["key"] in healthcare_mandatory_modules(institution_type),
                }
                items.append(entry)
                visible_modules.append(entry)
            if items:
                nav_groups.append({
                    "key": group["key"],
                    "code": str(group["order"]),
                    "name": group["name"],
                    "items": items,
                })
        return {
            "product_key": canonical_product,
            "product_name": product["name"],
            "institution_type": institution_type,
            "institution_type_label": institution["name"],
            "terminology": {
                "learner": "Patient",
                "learners": "Patients",
                "instructor": "Clinician",
                "instructors": "Clinical Staff",
                "cohort": "Care Team",
                "cohorts": "Care Teams",
                "period": "Encounter",
                "periods": "Clinical Encounters",
                "curriculum": "Care Services",
                "assessment": "Clinical Assessment",
            },
            "enabled_education_modules": sorted(enabled_set),
            "enabled_modules": sorted(enabled_set),
            "visible_modules": visible_modules,
            "navigation_groups": nav_groups,
        }

    inst = INSTITUTION_TYPE_BY_KEY.get(institution_type, INSTITUTION_TYPE_BY_KEY["custom"])
    nav_groups: list[dict[str, Any]] = []
    visible_modules: list[dict[str, Any]] = []
    for group in EDUCATION_MODULE_GROUPS:
        items = []
        for mod in EDUCATION_MODULES:
            if mod["group"] != group["key"]:
                continue
            if mod["key"] not in enabled_set:
                continue
            if mod["availability_status"] != "available":
                continue
            required_runtime = set(mod.get("runtime_modules", []))
            if not (required_runtime & effective_runtime_modules):
                continue
            if role_lower != "org_admin" and required_runtime and not (required_runtime & role_runtime):
                continue
            # Role-specific tailoring inside Education
            if role_lower == "guardian" and mod["key"] not in {
                "edu.parent_portal", "edu.parent_notifications", "edu.institution_notifications"
            }:
                continue
            if role_lower == "student" and mod["key"] not in {
                "edu.student_portal", "edu.student_service_requests", "edu.course_registration",
                "edu.transcripts", "edu.results_publishing", "edu.institution_notifications",
            }:
                continue
            if role_lower == "school_student" and mod["key"] != "edu.student_portal":
               continue

            entry = {
                "key": mod["key"],
                "name": mod["name"],
                "nav_label": mod["nav_label"],
                "description": mod["description"],
                "group": group["key"],
                "group_name": group["name"],
                "workspace_path": f"/app/{mod['runtime_modules'][0]}?section={mod['key']}",
                "runtime_module": mod["runtime_modules"][0],
                "mandatory": mod["mandatory"],
            }
            items.append(entry)
            visible_modules.append(entry)
        if items:
            nav_groups.append({
                "key": group["key"],
                "code": group["code"],
                "name": group["name"],
                "items": items,
            })

    inst_label = (
        custom_institution_type_name.strip()
        if institution_type == "custom" and custom_institution_type_name.strip()
        else inst["name"]
    )
    return {
        "product_key": canonical_product,
        "product_name": product["name"],
        "institution_type": institution_type,
        "institution_type_label": inst_label,
        "terminology": inst["terminology"],
        "enabled_education_modules": sorted(enabled_set),
        "enabled_modules": sorted(enabled_set),
        "visible_modules": visible_modules,
        "navigation_groups": nav_groups,
    }
