
import os
import unittest
from uuid import uuid4

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.services.dynamodb_claim_lock import (
    ClaimAlreadyExists,
    claim_delivery_in_dynamodb,
    get_delivery_claim,
    release_delivery_claim,
)


class TestDynamoDBClaimLockIntegration(unittest.TestCase):
    """Runs against DynamoDB Local when it is available."""

    @classmethod
    def setUpClass(cls):
        endpoint = os.getenv(
            "BLANKETRUN_DYNAMODB_ENDPOINT",
            "http://127.0.0.1:8001",
        )

        # Make application code use DynamoDB Local as well.
        os.environ["BLANKETRUN_DYNAMODB_ENDPOINT"] = endpoint

        # Dummy credentials are only for DynamoDB Local.
        os.environ["AWS_ACCESS_KEY_ID"] = "local"
        os.environ["AWS_SECRET_ACCESS_KEY"] = "local"
        os.environ.setdefault("AWS_DEFAULT_REGION", "ap-south-1")

        cls.table_name = os.getenv(
            "BLANKETRUN_CLAIMS_TABLE",
            "BlanketRun-DeliveryClaims",
        )

        client = boto3.client(
            "dynamodb",
            endpoint_url=endpoint,
            region_name=os.environ["AWS_DEFAULT_REGION"],
            aws_access_key_id="local",
            aws_secret_access_key="local",
        )

        try:
            client.describe_table(TableName=cls.table_name)
        except (BotoCoreError, ClientError, OSError) as error:
            raise unittest.SkipTest(
                f"DynamoDB Local/table unavailable: {error}"
            )

    def test_only_one_claim_can_be_created_for_a_delivery(self):
        delivery_id = f"integration-{uuid4()}"
        first_volunteer = "VOL-TEST-001"
        second_volunteer = "VOL-TEST-002"

        claim_delivery_in_dynamodb(
            delivery_id=delivery_id,
            volunteer_id=first_volunteer,
            volunteer_name="Volunteer One",
        )

        with self.assertRaises(ClaimAlreadyExists):
            claim_delivery_in_dynamodb(
                delivery_id=delivery_id,
                volunteer_id=second_volunteer,
                volunteer_name="Volunteer Two",
            )

        stored = get_delivery_claim(delivery_id)

        self.assertEqual(
            stored["volunteer_id"]["S"],
            first_volunteer,
        )

        self.assertTrue(
            release_delivery_claim(delivery_id, first_volunteer)
        )

        self.assertIsNone(get_delivery_claim(delivery_id))


if __name__ == "__main__":
    unittest.main()
