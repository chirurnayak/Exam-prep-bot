from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Document


def get_scoped_document(
    db: Session,
    document_id: int,
    owner_id: int,
    *,
    education_level: str,
    class_grade: str = "",
    university: str = "",
    scheme: str = "",
    branch: str = "",
    academic_year: str = "",
    semester: str = "",
    subject: str = "",
) -> Document:
    document = (
        db.query(Document)
        .filter(Document.id == document_id, Document.owner_id == owner_id)
        .first()
    )
    if not document:
        raise HTTPException(status_code=404, detail="Selected study material not found.")
    if document.education_level != education_level:
        raise HTTPException(status_code=409, detail="Selected document belongs to a different education level.")

    if education_level == "Engineering":
        scope = {
            "university": university,
            "scheme": scheme,
            "branch": branch,
            "academic_year": academic_year,
            "semester": semester,
            "subject": subject,
        }
        if university.strip().upper() != "VTU":
            raise HTTPException(status_code=422, detail="Only the VTU engineering curriculum is currently supported.")
        if not all(value.strip() for value in scope.values()):
            raise HTTPException(status_code=422, detail="Select a VTU scheme, branch, year, semester, and subject.")
        for field, value in scope.items():
            if getattr(document, field) != value:
                raise HTTPException(
                    status_code=409,
                    detail=f"Selected document does not match the active VTU {field.replace('_', ' ')}.",
                )
    else:
        if document.class_grade != class_grade:
            raise HTTPException(status_code=409, detail="Selected document belongs to a different NCERT class.")
        if subject and document.subject != subject:
            raise HTTPException(status_code=409, detail="Selected document belongs to a different NCERT subject.")

    return document
