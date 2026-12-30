import unittest
from unittest.mock import patch

from botocore.exceptions import ClientError

from sagemaker_core.main import resources


class WaiterTest(unittest.TestCase):
    def setUp(self):
        self.algorithm = resources.Algorithm.model_construct(algorithm_status="Pending")
        self.refresh = self._patch(resources.Algorithm, "refresh")
        self.sleep = self._patch(resources.time, "sleep")
        self._patch(resources, "Live")

    def _patch(self, obj, name):
        patcher = patch.object(obj, name)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_wait_for_status_polls_until_target(self):
        statuses = iter(["InProgress", "Completed"])

        def refresh():
            self.algorithm.algorithm_status = next(statuses)

        self.refresh.side_effect = refresh
        self.algorithm.wait_for_status("Completed", poll=3)
        self.assertEqual(self.refresh.call_count, 2)
        self.sleep.assert_called_once_with(3)

    def test_wait_for_status_raises_on_failure(self):
        self.algorithm.algorithm_status = "Failed"
        with self.assertRaises(resources.FailedStatusError):
            self.algorithm.wait_for_status("Completed")
        self.sleep.assert_not_called()

    def test_wait_for_status_checks_target_before_timeout(self):
        self.algorithm.wait_for_status("Pending", timeout=0)
        self.refresh.assert_called_once_with()
        self.sleep.assert_not_called()

    def test_wait_for_status_times_out(self):
        with self.assertRaises(resources.TimeoutExceededError):
            self.algorithm.wait_for_status("Completed", timeout=0)
        self.sleep.assert_not_called()

    def test_wait_for_delete_polls_until_not_found(self):
        self.algorithm.algorithm_status = "Deleting"
        missing = ClientError({"Error": {"Code": "ResourceNotFound"}}, "DescribeAlgorithm")
        self.refresh.side_effect = [None, missing]
        self.algorithm.wait_for_delete(poll=7)
        self.assertEqual(self.refresh.call_count, 2)
        self.sleep.assert_called_once_with(7)

    def test_wait_for_delete_propagates_unrelated_errors(self):
        error = ClientError({"Error": {"Code": "AccessDeniedException"}}, "DescribeAlgorithm")
        self.refresh.side_effect = error
        with self.assertRaises(ClientError) as raised:
            self.algorithm.wait_for_delete()
        self.assertIs(raised.exception, error)
        self.sleep.assert_not_called()

    def test_wait_for_delete_times_out(self):
        with self.assertRaises(resources.TimeoutExceededError):
            self.algorithm.wait_for_delete(timeout=0)
        self.sleep.assert_not_called()
