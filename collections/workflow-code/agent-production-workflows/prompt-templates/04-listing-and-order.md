# Listing draft and order handoff

Independent template; no marketplace access is implied.

Inputs: approved design; verified product facts; store ID; intended listing category; fulfillment constraints.

Task: write a listing draft using only supplied facts. Include title, description, tags, artifact references and missing fields. Do not invent material, shipping, availability or performance claims. Keep store IDs separate and retain the original order/listing identity through each transition. A draft may progress to approved only after explicit review.

Return JSON: {"store_id":"...","listing_id":"...","state":"draft","title":"...","description":"...","tags":[],"artifact_files":[],"missing_fields":[],"review_checks":[]}.

For a supplied fictional test order, produce order_received -> production -> review -> ready_for_delivery states with timestamps and artifact checks. A live connector is a separate integration task.
