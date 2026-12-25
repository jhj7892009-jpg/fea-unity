// CAD 좌표(오른손, Z가 위, mm)와 Unity 좌표(왼손, Y가 위)를 바꾼다. Y와 Z를 맞바꾸면 된다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using FeaUnity.Client;
using UnityEngine;

namespace FeaUnity
{
    public static class Cad
    {
        public static Vector3 ToUnity(double x, double y, double z) => new Vector3((float)x, (float)z, (float)y);
        public static Vector3 ToUnity(Json p) => ToUnity(p[0].Num(), p[1].Num(), p[2].Num());
        public static Vector3 ToCad(Vector3 v) => new Vector3(v.x, v.z, v.y);

        public static Vector3[] ToUnity(float[] a)
        {
            var r = new Vector3[a.Length / 3];
            for (int i = 0; i < r.Length; i++) r[i] = new Vector3(a[3 * i], a[3 * i + 2], a[3 * i + 1]);
            return r;
        }
    }

    /// <summary>응력 색. viridis: 밝기가 고르게 변해 없는 경계가 생겨 보이지 않는다.</summary>
    public static class ColorMap
    {
        static readonly Color32[] Viridis =
        {
            new Color32(68, 1, 84, 255), new Color32(72, 40, 120, 255), new Color32(62, 74, 137, 255),
            new Color32(49, 104, 142, 255), new Color32(38, 130, 142, 255), new Color32(31, 158, 137, 255),
            new Color32(53, 183, 121, 255), new Color32(109, 205, 89, 255), new Color32(180, 222, 44, 255),
            new Color32(253, 231, 37, 255),
        };

        public static Color At(float t)
        {
            float p = Mathf.Clamp01(t) * (Viridis.Length - 1);
            int i = Mathf.Min((int)p, Viridis.Length - 2);
            return Color.Lerp(Viridis[i], Viridis[i + 1], p - i);
        }

        /// <param name="raw">셰이더용이면 true(색을 바꾸지 않고 그대로), 화면 범례용이면 false</param>
        public static Texture2D Texture(bool reversed, bool raw)
        {
            const int n = 256;
            var t = new Texture2D(n, 1, TextureFormat.RGBA32, false, raw)
            { wrapMode = TextureWrapMode.Clamp, hideFlags = HideFlags.HideAndDontSave };
            for (int i = 0; i < n; i++) t.SetPixel(i, 0, At(reversed ? 1 - i / (n - 1f) : i / (n - 1f)));
            t.Apply();
            return t;
        }
    }
}
