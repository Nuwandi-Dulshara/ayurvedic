from datetime import date
from typing import Annotated, Literal

from pydantic import EmailStr, Field, StringConstraints, field_validator

from app.schemas.common import Input, Short

Password = Annotated[str, StringConstraints(strip_whitespace=False, min_length=8, max_length=128)]


class PatientRegistration(Input):
    fullName: Short
    dateOfBirth: date
    gender: Literal["Female", "Male", "Non-binary", "Prefer not to say"]
    email: EmailStr
    mobile: Annotated[str, StringConstraints(pattern=r"^[+0-9 ().-]{7,22}$")]
    address: Short
    password: Password
    consent: Literal[True]

    @field_validator("dateOfBirth")
    @classmethod
    def check_birth_date(cls, value):
        if value > date.today() or value.year < 1900:
            raise ValueError("Invalid date of birth.")
        return value


class Qualification(Input):
    degree: Short
    institution: Short
    year: int
    type: Short | None = None

    @field_validator("year")
    @classmethod
    def validate_year(cls, year):
        if not 1900 <= year <= date.today().year:
            raise ValueError("Invalid graduation year.")
        return year


class DoctorRegistration(PatientRegistration):
    identityNumber: Short
    registrationNumber: Short
    registeringAuthority: Short
    specializations: Short
    yearsOfExperience: int = Field(ge=0, le=100)
    clinicName: Short
    qualifications: list[Qualification] = Field(min_length=1, max_length=20)
    district: Short
    city: Short
    clinicAddress: Short
    consultationType: Literal["Physical", "Online", "Both"]
    consultationFee: float = Field(ge=0, allow_inf_nan=False)
    availableDays: Short
    languages: Short
    declaration: Literal[True]


class Login(Input):
    username: Short
    password: Annotated[str, StringConstraints(strip_whitespace=False, min_length=1, max_length=128)]
    rememberMe: bool = False


class Forgot(Input):
    email: EmailStr


class Reset(Input):
    token: str = Field(min_length=32, max_length=128)
    password: Password


class PasswordChange(Input):
    currentPassword: Annotated[str, StringConstraints(strip_whitespace=False, min_length=1, max_length=128)]
    newPassword: Password
