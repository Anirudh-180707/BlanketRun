"""
DynamoDB-backed ClaimLock and delivery lifecycle tracking for BlanketRun.

Uses DynamoDB Local when BLANKETRUN_DYNAMODB_ENDPOINT is set.
Otherwise, uses AWS credentials from the standard boto3 credential chain.
"""

import os
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError, BotoCoreError


class ClaimAlreadyExists(Exception):
    """A delivery already has a DynamoDB claim."""


class ClaimStateConflict(Exception):
    """A delivery claim has an unexpected state or owner."""


class ClaimLockUnavailable(Exception):
    """DynamoDB could not process a claim operation."""


def _dynamodb_client():
    endpoint_url = os.getenv("BLANKETRUN_DYNAMODB_ENDPOINT", "").strip()
    region_name = os.getenv("AWS_DEFAULT_REGION", "ap-south-1")

    if endpoint_url:
        return boto3.client(
            "dynamodb",
            endpoint_url=endpoint_url,
            region_name=region_name,
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID", "local"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY", "local"),
        )

    return boto3.client(
        "dynamodb",
        region_name=region_name,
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
                "updated_at": {"S": now},
            },
            ConditionExpression="attribute_not_exists(delivery_id)",
        )

        return {
            "delivery_id": str(delivery_id),
            "claimed_at": now,
        }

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


def update_delivery_status_in_dynamodb(
    delivery_id: int,
    volunteer_id: str,
    expected_status: str,
    new_status: str,
    note: str = "",
):
    """
    Update a delivery's lifecycle status only when its current status
    and assigned volunteer match the expected values.
    """
    allowed_transitions = {
        "CLAIMED": "IN_TRANSIT",
        "IN_TRANSIT": "DELIVERED",
    }

    if allowed_transitions.get(expected_status) != new_status:
        raise ValueError(
            f"Invalid delivery transition: {expected_status} -> {new_status}"
        )

    client = _dynamodb_client()
    now = datetime.now(timezone.utc).isoformat()

    expression_names = {
        "#status": "claim_status",
        "#updated": "updated_at",
        "#note": "delivery_note",
    }

    expression_values = {
        ":expected": {"S": expected_status},
        ":new": {"S": new_status},
        ":volunteer": {"S": volunteer_id},
        ":now": {"S": now},
        ":note": {"S": note},
    }

    update_expression = (
        "SET #status = :new, #updated = :now, #note = :note"
    )

    if new_status == "IN_TRANSIT":
        expression_names["#picked_up"] = "picked_up_at"
        update_expression += ", #picked_up = :now"

    elif new_status == "DELIVERED":
        expression_names["#delivered"] = "delivered_at"
        update_expression += ", #delivered = :now"

    try:
        response = client.update_item(
            TableName=_table_name(),
            Key={
                "delivery_id": {"S": str(delivery_id)},
            },
            UpdateExpression=update_expression,
            ConditionExpression=(
                "volunteer_id = :volunteer AND #status = :expected"
            ),
            ExpressionAttributeNames=expression_names,
            ExpressionAttributeValues=expression_values,
            ReturnValues="ALL_NEW",
        )

        return response.get("Attributes", {})

    except ClientError as error:
        code = error.response.get("Error", {}).get("Code", "")

        if code == "ConditionalCheckFailedException":
            raise ClaimStateConflict(
                "DynamoDB rejected the update because the volunteer "
                "or current delivery status did not match."
            ) from error

        raise ClaimLockUnavailable(
            f"DynamoDB returned {code or 'a client error'}."
        ) from error

    except BotoCoreError as error:
        raise ClaimLockUnavailable(str(error)) from error


def release_delivery_claim(delivery_id: int, volunteer_id: str):
    """Compensate a failed SQLite claim update."""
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
