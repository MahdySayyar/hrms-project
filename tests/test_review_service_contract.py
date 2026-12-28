"""Exercise the review service contract without HTTP, SQL or a real clock."""
import unittest
from contextlib import nullcontext
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

from app.request_workflow.domain import Reviewer, ReviewError
from app.request_workflow.service import RequestReviewService


class ReviewServiceContract(unittest.TestCase):
    def setUp(self):
        self.item = SimpleNamespace(id=12, kind="leave", employee_id=8, status="pending")
        self.repo = Mock(spec=["transaction", "locked_request", "locked_employee",
                               "has_approved_overlap", "save_decision"])
        self.repo.transaction.return_value = nullcontext()
        self.repo.locked_request.return_value = self.item
        self.repo.locked_employee.return_value = object()
        self.repo.has_approved_overlap.return_value = False
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.clock = Mock(return_value=self.now)
        self.service = RequestReviewService(self.repo, self.clock)
        self.admin = Reviewer(7, "admin", 3, 5)

    def test_approval_uses_scoped_reviewer_and_injected_time(self):
        result = self.service.review(12, "approved", "", self.admin)
        self.assertTrue(result.changed)
        self.repo.locked_employee.assert_called_once_with(8, self.admin)
        self.repo.has_approved_overlap.assert_called_once_with(self.item)
        self.repo.save_decision.assert_called_once_with(self.item, "approved", "", 7, self.now)

    def test_missing_reason_stops_before_transaction(self):
        with self.assertRaises(ReviewError) as error:
            self.service.review(12, "rejected", " ", self.admin)
        self.assertEqual(error.exception.code, "REJECTION_REASON_REQUIRED")
        self.repo.transaction.assert_not_called()

    def test_identical_retry_never_timestamps_or_writes(self):
        self.item.status = "approved"
        result = self.service.review(12, "approved", "", self.admin)
        self.assertFalse(result.changed)
        self.clock.assert_not_called()
        self.repo.save_decision.assert_not_called()
