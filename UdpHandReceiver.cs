// UdpHandReceiver.cs
// Attach to any GameObject in your Unity scene (e.g., an empty "Network")
// Listens for UDP JSON messages from kinect_hand_stream.py and exposes latest hand data.

using System;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using UnityEngine;

[DefaultExecutionOrder(-1000)]
public class UdpHandReceiver : MonoBehaviour
{
    public int listenPort = 5052;
    public string listenIP = "127.0.0.1";

    public volatile Vector3 handPosWorld = Vector3.zero;
    public volatile bool hasHand = false;
    public volatile float pinch = 0f;

    UdpClient client;
    Thread thread;
    object _lock = new object();

    void Start()
    {
        client = new UdpClient(new IPEndPoint(IPAddress.Parse(listenIP), listenPort));
        thread = new Thread(ReceiveLoop) { IsBackground = true };
        thread.Start();
    }

    void OnDestroy()
    {
        try { client?.Close(); } catch { }
        try { thread?.Abort(); } catch { }
    }

    void ReceiveLoop()
    {
        IPEndPoint remoteEP = new IPEndPoint(IPAddress.Any, 0);
        while (true)
        {
            try
            {
                var data = client.Receive(ref remoteEP);
                var json = Encoding.UTF8.GetString(data);
                var msg = JsonUtility.FromJson<Wrapper>(json);
                if (msg != null && msg.hand != null)
                {
                    Vector3 camSpace = new Vector3(msg.hand.xyz_m[0], -msg.hand.xyz_m[1], msg.hand.xyz_m[2]); // flip Y
                    // Basic mapping from camera space (meters) to Unity world (meters)
                    // We'll place the hand relative to a virtual camera at origin looking +Z.
                    lock (_lock)
                    {
                        handPosWorld = camSpace;
                        pinch = msg.hand.pinch;
                        hasHand = true;
                    }
                }
                else
                {
                    lock (_lock) { hasHand = false; }
                }
            }
            catch { /* swallow */ }
        }
    }

    [Serializable]
    class Wrapper
    {
        public Hand hand;
    }

    [Serializable]
    class Hand
    {
        public float[] xyz_m;
        public float pinch;
    }
}
