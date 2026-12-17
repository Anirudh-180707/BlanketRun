"""
DynamoDB-backed ClaimLock for BlanketRun.

The default endpoint points to local DynamoDB. This module intentionally
does not silently fall back to AWS cloud resources.
"""

import os
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError, BotoCoreError


class ClaimAlreadyExists(Exception):
    """A delivery already has a DynamoDB claim."""


class ClaimLockUnavailable(Exception):
    """DynamoDB could not process a claim operation."""


def _dynamodb_client():
    endpoint_url = os.getenv(
        "BLANKETRUN_DYNAMODB_ENDPOINT",
        "http://127.0.0.1:8001",
    )
    region_name = os.getenv("AWS_DEFAULT_REGION", "ap-south-1")

    # Explicit local credentials are used only for the local emulator.
    # They are not valid AWS cloud credentials.
    return boto3.client(
        "dynamodb",
        endpoint_url=endpoint_url,
        region_name=region_name,
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "local"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "local"),
    )


def _table_name():
    return os.getenv(
        "BLANKETRUN_CLAIMS_TABLE",
        "BlanketRun-DeliveryClaims",
    )


def claim_delivery_in_dynamodb(
    delivery_id: int,
    volunteer_id: str,
    volunteer_name: str,
    volunteer_phone: str = "",
):
    """Acquire a delivery claim only if no claim item exists."""
    client = _dynamodb_client()
    now = datetime.now(timezone.utc).isoformat()

    try:
        client.put_item(
            TableName=_table_name(),
            Item={
                "delivery_id": {"S": str(delivery_id)},
                "volunteer_id": {"S": volunteer_id},
                "volunteer_name": {"S": volunteer_name},
                "volunteer_phone": {"S": volunteer_phone},
                "claim_status": {"S": "CLAIMED"},
                "claimed_at": {"S": now},
            },
            ConditionExpression="attribute_not_exists(delivery_id)",
        )
        return {"delivery_id": str(delivery_id), "claimed_at": now}

    except ClientError as error:
        code = error.response.get("Error", {}).get("Code", "")

        if code == "ConditionalCheckFailedException":
            raise ClaimAlreadyExists(
                f"Delivery {delivery_id} already has a claim."
            ) from error

        raise ClaimLockUnavailable(
            f"DynamoDB returned {code or 'a client error'}."
        ) from error

    except BotoCoreError as error:
        raise ClaimLockUnavailable(str(error)) from error


def release_delivery_claim(delivery_id: int, volunteer_id: str):
    """
    Compensate a failed SQLite claim update.

    The conditional delete prevents one request from releasing another
    volunteer's claim.
    """
    client = _dynamodb_client()

    try:
        client.delete_item(
            TableName=_table_name(),
            Key={"delivery_id": {"S": str(delivery_id)}},
            ConditionExpression="volunteer_id = :volunteer_id",
            ExpressionAttributeValues={
                ":volunteer_id": {"S": volunteer_id},
            },
        )
    except ClientError as error:
        code = error.response.get("Error", {}).get("Code", "")

        if code == "ConditionalCheckFailedException":
            return False

        raise ClaimLockUnavailable(
            f"Could not release DynamoDB claim ({code or 'client error'})."
        ) from error

    return True


def get_delivery_claim(delivery_id: int):
    """Return the claim record, or None when no claim exists."""
    client = _dynamodb_client()

    try:
        response = client.get_item(
            TableName=_table_name(),
            Key={"delivery_id": {"S": str(delivery_id)}},
            ConsistentRead=True,
        )
    except (ClientError, BotoCoreError) as error:
        raise ClaimLockUnavailable(str(error)) from error

    return response.get("Item")
