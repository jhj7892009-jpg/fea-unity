// 부품 둘레를 도는 카메라. 입력은 FeaApp이 넘겨준다 (구형, 신형 입력 시스템 모두에서 동작).
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using UnityEngine;

namespace FeaUnity
{
    [RequireComponent(typeof(Camera))]
    public sealed class OrbitCamera : MonoBehaviour
    {
        public Vector3 Home;                            // 부품이 놓인 중심
        float yaw, pitch, distance;
        Vector3 target;

        public Camera Camera { get; private set; }

        void Awake()
        {
            Camera = GetComponent<Camera>();
            Camera.fieldOfView = 35;
            Camera.nearClipPlane = 0.05f;
            Camera.farClipPlane = 200;
            Camera.clearFlags = CameraClearFlags.SolidColor;
            Camera.backgroundColor = new Color(0.93f, 0.945f, 0.96f);
        }

        public void ResetView()
        {
            yaw = -35; pitch = 28; distance = 21; target = Home;
            Apply();
        }

        public void Rotate(Vector2 pixels)
        {
            yaw += pixels.x * 0.35f;
            pitch = Mathf.Clamp(pitch + pixels.y * 0.35f, -89, 89);
            Apply();
        }

        public void Pan(Vector2 pixels)
        {
            float perPixel = 2 * distance * Mathf.Tan(Camera.fieldOfView * Mathf.Deg2Rad / 2) / Mathf.Max(Camera.pixelHeight, 1);
            target += (-transform.right * pixels.x + transform.up * pixels.y) * perPixel;
            Apply();
        }

        public void Zoom(float notches)
        {
            distance = Mathf.Clamp(distance * Mathf.Pow(1.05f, notches), 1, 100);
            Apply();
        }

        void Apply()
        {
            var q = Quaternion.Euler(pitch, yaw, 0);
            transform.SetPositionAndRotation(target - q * Vector3.forward * distance, q);
        }
    }
}
