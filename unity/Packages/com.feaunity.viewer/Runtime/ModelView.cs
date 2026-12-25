// 부품과 결과를 3D로 그린다. 계산은 하지 않고 엔진이 준 배열을 보여 주기만 한다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using System;
using System.Collections.Generic;
using FeaUnity.Client;
using UnityEngine;
using UnityEngine.Rendering;

namespace FeaUnity
{
    public enum ResultField { Stress, Displacement, Safety }

    public sealed class ModelView : MonoBehaviour
    {
        public const float ViewSize = 10f;              // 부품 대각선을 화면에서 이 길이로 맞춘다

        Mesh surface, lines, resultSurface, resultLines, arrowMesh;
        MeshFilter surfaceFilter, lineFilter;
        Material surfaceMat, lineMat, arrowMat;
        Texture2D lut, lutReversed;
        readonly List<GameObject> arrows = new List<GameObject>();

        float[] pickXyz;
        int[] pickTris, triFace;
        Color32[] faceColors;
        Vector3[] resultPos, resultDisp;
        float[] values;

        public float Diagonal { get; private set; } = 1;
        public bool ShowingResult { get; private set; }
        public float ValueMax { get; private set; }
        public Vector3 MaxPoint { get; private set; }   // 값이 가장 큰(안전율은 가장 작은) 곳, 변형 포함

        int peak = -1;

        void Awake()
        {
            bool linear = QualitySettings.activeColorSpace == ColorSpace.Linear;
            surfaceMat = NewMaterial("FeaSurface", linear);
            lineMat = NewMaterial("FeaLine", linear);
            arrowMat = NewMaterial("FeaSurface", linear);
            lut = ColorMap.Texture(false, true);
            lutReversed = ColorMap.Texture(true, true);
            surfaceFilter = Child("표면", surfaceMat);
            lineFilter = Child("선", lineMat);
        }

        static Material NewMaterial(string shader, bool linear)
        {
            var s = Resources.Load<Shader>("FeaUnity/" + shader);
            if (s == null) throw new InvalidOperationException("셰이더를 찾을 수 없습니다: " + shader);
            var m = new Material(s) { hideFlags = HideFlags.HideAndDontSave };
            m.SetFloat("_LinearSpace", linear ? 1 : 0);
            return m;
        }

        MeshFilter Child(string label, Material m)
        {
            var g = new GameObject(label);
            g.transform.SetParent(transform, false);
            var r = g.AddComponent<MeshRenderer>();
            r.sharedMaterial = m;
            r.shadowCastingMode = ShadowCastingMode.Off;
            r.receiveShadows = false;
            return g.AddComponent<MeshFilter>();
        }

        static Mesh NewMesh() => new Mesh { indexFormat = IndexFormat.UInt32, hideFlags = HideFlags.HideAndDontSave };

        void OnDestroy()
        {
            foreach (var o in new UnityEngine.Object[]
                     { surface, lines, resultSurface, resultLines, arrowMesh, surfaceMat, lineMat, arrowMat, lut, lutReversed })
                if (o != null) Destroy(o);
        }

        // -------------------------------------------------------------- 면 고르기 화면
        public void SetModel(FeaArrays preview, Json bbox)
        {
            Vector3 lo = Cad.ToUnity(bbox[0]), hi = Cad.ToUnity(bbox[1]);
            Diagonal = Mathf.Max((hi - lo).magnitude, 1e-6f);
            float s = ViewSize / Diagonal;
            transform.localScale = Vector3.one * s;
            transform.localPosition = -(lo + hi) / 2 * s;

            pickXyz = preview.Floats("xyz");
            pickTris = preview.Ints("tris");
            triFace = preview.Ints("tri_face");
            // 면마다 색이 달라야 하므로 삼각형끼리 꼭짓점을 나눠 쓰지 않는다
            var p = Cad.ToUnity(pickXyz);
            var v = new Vector3[pickTris.Length];
            var idx = new int[pickTris.Length];
            for (int i = 0; i < v.Length; i++) { v[i] = p[pickTris[i]]; idx[i] = i; }
            faceColors = new Color32[v.Length];

            Replace(ref surface, v, idx, MeshTopology.Triangles);
            Replace(ref lines, p, preview.Ints("lines"), MeshTopology.Lines);
            ClearResult();
        }

        static void Replace(ref Mesh mesh, Vector3[] v, int[] idx, MeshTopology kind)
        {
            if (mesh != null) Destroy(mesh);
            mesh = NewMesh();
            mesh.vertices = v;
            mesh.SetIndices(idx, kind, 0);
            mesh.RecalculateBounds();
        }

        public void PaintFaces(Func<int, Color32> colorOf)
        {
            if (surface == null) return;
            for (int t = 0; t < triFace.Length; t++)
                faceColors[3 * t] = faceColors[3 * t + 1] = faceColors[3 * t + 2] = colorOf(triFace[t]);
            surface.colors32 = faceColors;
        }

        /// <summary>광선이 맞은 면 번호, 없으면 -1</summary>
        public int PickFace(Ray ray)
        {
            if (pickXyz == null) return -1;
            Vector3 o = Cad.ToCad(transform.InverseTransformPoint(ray.origin));
            Vector3 d = Cad.ToCad(transform.InverseTransformVector(ray.direction));
            int t = MeshPick.Raycast(pickXyz, pickTris, o.x, o.y, o.z, d.x, d.y, d.z);
            return t < 0 ? -1 : triFace[t];
        }

        public Vector3 WorldPoint(Vector3 cadInUnityAxes) => transform.TransformPoint(cadInUnityAxes);

        // -------------------------------------------------------------- 결과 화면
        public void SetResult(FeaArrays r)
        {
            resultPos = Cad.ToUnity(r.Floats("xyz"));
            Replace(ref resultSurface, resultPos, r.Ints("tris"), MeshTopology.Triangles);
            Replace(ref resultLines, resultPos, r.Ints("lines"), MeshTopology.Lines);
            // 변형하면 원래 범위를 벗어나므로, 화면 밖이라고 잘못 숨기지 않게 넉넉히 잡는다
            var b = resultSurface.bounds;
            b.Expand(b.size.magnitude * 2);
            resultSurface.bounds = resultLines.bounds = b;
            ShowingResult = true;
            Refresh();
        }

        public void SetDisplacement(float[] disp)
        {
            resultDisp = Cad.ToUnity(disp);
            resultSurface.SetUVs(1, resultDisp);
            resultLines.SetUVs(1, resultDisp);
        }

        public void SetValues(float[] v, bool safety)
        {
            values = v;
            var uv = new Vector2[v.Length];
            peak = 0;
            float max = float.MinValue;
            for (int i = 0; i < v.Length; i++)
            {
                uv[i].x = v[i];
                max = Mathf.Max(max, v[i]);
                if (safety ? v[i] < v[peak] : v[i] > v[peak]) peak = i;
            }
            ValueMax = max;
            resultSurface.SetUVs(0, uv);
            surfaceMat.SetTexture("_Lut", safety ? lutReversed : lut);
            surfaceMat.SetFloat("_Mode", safety ? 2 : 1);
        }

        public float PeakValue => peak >= 0 && values != null ? values[peak] : 0;

        public void SetRange(float min, float max)
        {
            surfaceMat.SetFloat("_Min", min);
            surfaceMat.SetFloat("_Max", max);
        }

        public void SetDeform(float scale)
        {
            surfaceMat.SetFloat("_Deform", scale);
            lineMat.SetFloat("_Deform", scale);
            if (ShowingResult && peak >= 0 && resultDisp != null)
                MaxPoint = WorldPoint(resultPos[peak] + resultDisp[peak] * scale);
        }

        public void ClearResult()
        {
            ShowingResult = false;
            peak = -1;
            surfaceMat.SetFloat("_Mode", 0);
            SetDeform(0);
            Refresh();
        }

        public void ShowResult(bool on)
        {
            ShowingResult = on && resultSurface != null;
            if (!ShowingResult) { surfaceMat.SetFloat("_Mode", 0); SetDeform(0); }
            Refresh();
        }

        public bool Wireframe
        {
            get => wireframe;
            set { wireframe = value; Refresh(); }
        }
        bool wireframe;

        void Refresh()
        {
            surfaceFilter.sharedMesh = ShowingResult ? resultSurface : surface;
            lineFilter.sharedMesh = ShowingResult ? (wireframe ? resultLines : null) : lines;
            foreach (var a in arrows) a.SetActive(!ShowingResult);
        }

        // -------------------------------------------------------------- 하중 화살표
        public void SetArrows(IEnumerable<(Vector3 tip, Vector3 direction)> list)
        {
            foreach (var a in arrows) Destroy(a);
            arrows.Clear();
            if (arrowMesh == null) arrowMesh = BuildArrow(new Color32(214, 57, 45, 255));
            foreach (var (tip, direction) in list)
            {
                if (direction.sqrMagnitude < 1e-12f) continue;
                var f = Child("하중", arrowMat);
                f.sharedMesh = arrowMesh;
                f.transform.localPosition = tip;        // 화살촉이 면의 중심에 닿는다
                f.transform.localRotation = Quaternion.FromToRotation(Vector3.up, direction.normalized);
                f.transform.localScale = Vector3.one * (Diagonal * 0.22f);
                arrows.Add(f.gameObject);
            }
            Refresh();
        }

        /// <summary>끝이 원점이고 +Y를 가리키는 길이 1 화살표</summary>
        static Mesh BuildArrow(Color32 color)
        {
            const int n = 20;
            var v = new List<Vector3>();
            var t = new List<int>();
            void Ring(float r, float y)
            {
                for (int i = 0; i < n; i++)
                {
                    float a = 2 * Mathf.PI * i / n;
                    v.Add(new Vector3(r * Mathf.Cos(a), y, r * Mathf.Sin(a)));
                }
            }
            void Join(int a, int b)
            {
                for (int i = 0; i < n; i++)
                {
                    int k = (i + 1) % n;
                    t.AddRange(new[] { a + i, b + i, b + k, a + i, b + k, a + k });
                }
            }
            Ring(0, -1); Ring(.03f, -1); Ring(.03f, -.3f); Ring(.09f, -.3f); Ring(0, 0);
            for (int r = 0; r < 4; r++) Join(r * n, (r + 1) * n);
            var m = NewMesh();
            m.SetVertices(v);
            m.SetTriangles(t, 0);
            var c = new Color32[v.Count];
            for (int i = 0; i < c.Length; i++) c[i] = color;
            m.colors32 = c;
            m.RecalculateBounds();
            return m;
        }
    }
}
