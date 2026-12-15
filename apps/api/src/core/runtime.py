import uuid

# Stable per-process instance id used to prevent redis loopback duplicates.
INSTANCE_ID = str(uuid.uuid4())
