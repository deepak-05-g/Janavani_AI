"""Run the questions in template order and save only confirmed values."""

from .extractor import FormEngine
from .models import ExtractionResult, FieldValues, FormDraft, Question


class FormSession:
    def __init__(self, engine: FormEngine | None = None):
        self.engine = engine if engine is not None else FormEngine()
        self._confirmed: FieldValues = {}
        self._pending: FieldValues = {}

    @property
    def current_question(self) -> Question | None:
        for field_id in self.engine.template.question_order:
            if field_id not in self._confirmed:
                return self.engine.template.properties[field_id].question(field_id)
        return None

    def submit(self, *, kannada: str | None = None, english: str | None = None) -> ExtractionResult:
        question = self.current_question
        if question is None:
            raise ValueError("The form is already complete.")
        self._pending.clear()
        result = self.engine.extract(question.field_id, kannada=kannada, english=english)
        if result.status == "needs_confirmation":
            conflicts = [
                key for key, value in result.values.items()
                if key in self._confirmed and self._confirmed[key] != value
            ]
            if conflicts:
                return result.model_copy(update={
                    "status": "needs_correction",
                    "values": {},
                    "prompt_kn": "ಹಿಂದೆ ದೃಢೀಕರಿಸಿದ ಮೌಲ್ಯಕ್ಕೆ ಹೊಂದುವ ಉತ್ತರವನ್ನು ಮತ್ತೆ ನೀಡಿ.",
                })
            self._pending = result.values.copy()
        return result

    def reject(self) -> None:
        """Discard the current proposal and keep the current question."""
        self._pending.clear()

    def confirm(self) -> FormDraft:
        if not self._pending:
            raise ValueError("There is no valid proposal to confirm.")
        self._confirmed.update(self._pending)
        self._pending.clear()
        return self.draft()

    def draft(self) -> FormDraft:
        question = self.current_question
        return FormDraft(
            template_id=self.engine.template.template_id,
            template_version=self.engine.template.version,
            confirmed=self._confirmed.copy(),
            current_question=question,
            complete=question is None,
        )
