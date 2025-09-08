// HandInteractor.cs
// Attach to a Hand visual (e.g., a sphere) with a Rigidbody (isKinematic=true) and a SphereCollider.
// This script moves the hand proxy to the latest position from UdpHandReceiver and handles simple "grab" with pinch.

using UnityEngine;

[RequireComponent(typeof(Rigidbody))]
public class HandInteractor : MonoBehaviour
{
    public UdpHandReceiver receiver;
    public Transform cameraRig; // the reference camera for hand space (optional). If null, uses world origin.
    public float worldScale = 1.0f; // scale from meters to Unity units (1 = 1m)
    public float followLerp = 30f;  // smoothing
    public float zOffset = 0.0f;    // push hand forward/backward

    Rigidbody rb;
    FixedJoint grabJoint;
    Collider hovered;
    float pinch;

    void Awake()
    {
        rb = GetComponent<Rigidbody>();
        rb.isKinematic = true;
    }

    void FixedUpdate()
    {
        if (receiver == null) return;

        if (receiver.hasHand)
        {
            Vector3 camSpace = receiver.handPosWorld;
            if (cameraRig != null)
                camSpace = cameraRig.TransformPoint(camSpace + new Vector3(0,0,zOffset));
            else
                camSpace += new Vector3(0,0,zOffset);

            Vector3 target = camSpace * worldScale;
            rb.MovePosition(Vector3.Lerp(transform.position, target, 1 - Mathf.Exp(-followLerp * Time.fixedDeltaTime)));
            pinch = receiver.pinch;

            // Simple grab logic: if pinching and hovering something grabbable, attach joint
            if (pinch > 0.6f && grabJoint == null && hovered != null)
            {
                var grbRb = hovered.attachedRigidbody;
                if (grbRb != null)
                {
                    grabJoint = gameObject.AddComponent<FixedJoint>();
                    grabJoint.connectedBody = grbRb;
                    grabJoint.breakForce = 1000f;
                    grabJoint.breakTorque = 1000f;
                }
            }
            else if (pinch < 0.3f && grabJoint != null)
            {
                Destroy(grabJoint);
                grabJoint = null;
            }
        }
        else
        {
            // no hand – optionally fade or return to rest
        }
    }

    void OnTriggerEnter(Collider other) { hovered = other; }
    void OnTriggerExit(Collider other) { if (hovered == other) hovered = null; }
}
