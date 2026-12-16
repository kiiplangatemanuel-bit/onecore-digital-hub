"""Higher-education academic delivery models; all records remain tenant/branch scoped."""
from datetime import date, datetime, timezone
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

def _now():
    return datetime.now(timezone.utc)

class EducationAcademicYear(Base):
    __tablename__ = "education_academic_years"
    __table_args__ = (UniqueConstraint("organization_id","code",name="uq_education_academic_year_org_code"), CheckConstraint("end_date > start_date",name="ck_education_academic_year_dates"), CheckConstraint("status IN ('planned','active','closed')",name="ck_education_academic_year_status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    branch_id: Mapped[str|None] = mapped_column(ForeignKey("branches.id",ondelete="RESTRICT"),nullable=True,index=True)
    code: Mapped[str] = mapped_column(String(32),nullable=False)
    name: Mapped[str] = mapped_column(String(120),nullable=False)
    start_date: Mapped[date] = mapped_column(Date,nullable=False)
    end_date: Mapped[date] = mapped_column(Date,nullable=False)
    status: Mapped[str] = mapped_column(String(16),nullable=False,default="planned",server_default="planned")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=_now)

class EducationSemester(Base):
    __tablename__ = "education_semesters"
    __table_args__ = (UniqueConstraint("organization_id","academic_year_id","code",name="uq_education_semester_year_code"), CheckConstraint("end_date > start_date",name="ck_education_semester_dates"), CheckConstraint("status IN ('planned','open','closed')",name="ck_education_semester_status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    branch_id: Mapped[str|None] = mapped_column(ForeignKey("branches.id",ondelete="RESTRICT"),nullable=True,index=True)
    academic_year_id: Mapped[int] = mapped_column(ForeignKey("education_academic_years.id",ondelete="RESTRICT"),nullable=False,index=True)
    code: Mapped[str] = mapped_column(String(32),nullable=False)
    name: Mapped[str] = mapped_column(String(120),nullable=False)
    start_date: Mapped[date] = mapped_column(Date,nullable=False)
    end_date: Mapped[date] = mapped_column(Date,nullable=False)
    status: Mapped[str] = mapped_column(String(16),nullable=False,default="planned",server_default="planned")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=_now)

class EducationUnit(Base):
    __tablename__ = "education_units"
    __table_args__ = (UniqueConstraint("organization_id","code",name="uq_education_unit_org_code"), CheckConstraint("credit_value > 0",name="ck_education_unit_credit_positive"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    branch_id: Mapped[str|None] = mapped_column(ForeignKey("branches.id",ondelete="RESTRICT"),nullable=True,index=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("education_departments.id",ondelete="RESTRICT"),nullable=False,index=True)
    code: Mapped[str] = mapped_column(String(40),nullable=False)
    name: Mapped[str] = mapped_column(String(220),nullable=False)
    description: Mapped[str] = mapped_column(Text,nullable=False,default="",server_default="")
    credit_value: Mapped[int] = mapped_column(Integer,nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean,nullable=False,default=True,server_default=text("true"))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=_now)

class EducationCurriculum(Base):
    __tablename__ = "education_curricula"
    __table_args__ = (UniqueConstraint("organization_id","code",name="uq_education_curriculum_org_code"), CheckConstraint("level >= 1",name="ck_education_curriculum_level"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    branch_id: Mapped[str|None] = mapped_column(ForeignKey("branches.id",ondelete="RESTRICT"),nullable=True,index=True)
    programme_id: Mapped[int] = mapped_column(ForeignKey("education_programmes.id",ondelete="RESTRICT"),nullable=False,index=True)
    code: Mapped[str] = mapped_column(String(40),nullable=False)
    name: Mapped[str] = mapped_column(String(180),nullable=False)
    level: Mapped[int] = mapped_column(Integer,nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean,nullable=False,default=True,server_default=text("true"))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=_now)

class EducationCurriculumUnit(Base):
    __tablename__ = "education_curriculum_units"
    __table_args__ = (UniqueConstraint("organization_id","curriculum_id","unit_id",name="uq_education_curriculum_unit"), CheckConstraint("semester_number >= 1",name="ck_education_curriculum_semester_number"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    branch_id: Mapped[str|None] = mapped_column(ForeignKey("branches.id",ondelete="RESTRICT"),nullable=True,index=True)
    curriculum_id: Mapped[int] = mapped_column(ForeignKey("education_curricula.id",ondelete="CASCADE"),nullable=False,index=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("education_units.id",ondelete="RESTRICT"),nullable=False,index=True)
    semester_number: Mapped[int] = mapped_column(Integer,nullable=False)
    is_compulsory: Mapped[bool] = mapped_column(Boolean,nullable=False,default=True,server_default=text("true"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id",ondelete="SET NULL"),nullable=True)

class EducationUnitPrerequisite(Base):
    __tablename__ = "education_unit_prerequisites"
    __table_args__ = (UniqueConstraint("organization_id","unit_id","prerequisite_unit_id",name="uq_education_unit_prerequisite"), CheckConstraint("unit_id <> prerequisite_unit_id",name="ck_education_unit_not_own_prerequisite"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("education_units.id",ondelete="CASCADE"),nullable=False,index=True)
    prerequisite_unit_id: Mapped[int] = mapped_column(ForeignKey("education_units.id",ondelete="RESTRICT"),nullable=False,index=True)

class EducationLecturerAssignment(Base):
    __tablename__ = "education_lecturer_assignments"
    __table_args__ = (UniqueConstraint("organization_id","semester_id","unit_id","lecturer_user_id",name="uq_education_lecturer_unit_assignment"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    branch_id: Mapped[str|None] = mapped_column(ForeignKey("branches.id",ondelete="RESTRICT"),nullable=True,index=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("education_semesters.id",ondelete="RESTRICT"),nullable=False,index=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("education_units.id",ondelete="RESTRICT"),nullable=False,index=True)
    lecturer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id",ondelete="RESTRICT"),nullable=False,index=True)
    assigned_by: Mapped[int] = mapped_column(ForeignKey("users.id"),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=_now)

class EducationCourseRegistration(Base):
    __tablename__ = "education_course_registrations"
    __table_args__ = (UniqueConstraint("organization_id","student_id","semester_id","unit_id",name="uq_education_course_registration"), CheckConstraint("status IN ('registered','dropped','completed','failed')",name="ck_education_course_registration_status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    branch_id: Mapped[str|None] = mapped_column(ForeignKey("branches.id",ondelete="RESTRICT"),nullable=True,index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id",ondelete="RESTRICT"),nullable=False,index=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("education_semesters.id",ondelete="RESTRICT"),nullable=False,index=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("education_units.id",ondelete="RESTRICT"),nullable=False,index=True)
    status: Mapped[str] = mapped_column(String(16),nullable=False,default="registered",server_default="registered")
    registered_by: Mapped[int] = mapped_column(ForeignKey("users.id"),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=_now)

class EducationAttendanceSession(Base):
    __tablename__ = "education_attendance_sessions"
    __table_args__ = (UniqueConstraint("organization_id","semester_id","unit_id","session_date","session_code",name="uq_education_attendance_session"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    branch_id: Mapped[str|None] = mapped_column(ForeignKey("branches.id",ondelete="RESTRICT"),nullable=True,index=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("education_semesters.id",ondelete="RESTRICT"),nullable=False,index=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("education_units.id",ondelete="RESTRICT"),nullable=False,index=True)
    session_date: Mapped[date] = mapped_column(Date,nullable=False)
    session_code: Mapped[str] = mapped_column(String(32),nullable=False)
    topic: Mapped[str] = mapped_column(String(240),nullable=False,default="",server_default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=_now)

class EducationAttendanceRecord(Base):
    __tablename__ = "education_attendance_records"
    __table_args__ = (UniqueConstraint("organization_id","session_id","student_id",name="uq_education_attendance_student_session"), CheckConstraint("status IN ('present','absent','late','excused')",name="ck_education_attendance_status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    branch_id: Mapped[str|None] = mapped_column(ForeignKey("branches.id",ondelete="RESTRICT"),nullable=True,index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("education_attendance_sessions.id",ondelete="CASCADE"),nullable=False,index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id",ondelete="RESTRICT"),nullable=False,index=True)
    status: Mapped[str] = mapped_column(String(16),nullable=False)
    marked_by: Mapped[int] = mapped_column(ForeignKey("users.id"),nullable=False)
    marked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=_now)

class EducationProgressionRecord(Base):
    __tablename__ = "education_progression_records"
    __table_args__ = (CheckConstraint("to_level > from_level",name="ck_education_progression_level"), CheckConstraint("status IN ('proposed','approved','rejected')",name="ck_education_progression_status"))
    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id",ondelete="CASCADE"),nullable=False,index=True)
    branch_id: Mapped[str|None] = mapped_column(ForeignKey("branches.id",ondelete="RESTRICT"),nullable=True,index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("education_students.id",ondelete="RESTRICT"),nullable=False,index=True)
    from_level: Mapped[int] = mapped_column(Integer,nullable=False)
    to_level: Mapped[int] = mapped_column(Integer,nullable=False)
    status: Mapped[str] = mapped_column(String(16),nullable=False,default="proposed",server_default="proposed")
    reason: Mapped[str] = mapped_column(String(1200),nullable=False)
    proposed_by: Mapped[int] = mapped_column(ForeignKey("users.id"),nullable=False)
    decided_by: Mapped[int|None] = mapped_column(ForeignKey("users.id"),nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,default=_now)
