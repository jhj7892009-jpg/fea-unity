// 화면에서 고른 조건을 모아 엔진이 읽는 JSON으로 만든다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using System.Collections.Generic;
using System.Globalization;
using System.Linq;

namespace FeaUnity.Client
{
    public enum ConditionKind { Fixed, Force, Pressure, Gravity }

    /// <summary>고정이나 하중 한 줄</summary>
    public sealed class Condition
    {
        public ConditionKind Kind;
        public int[] Faces = System.Array.Empty<int>();
        public string Dirs = "xyz";                     // 고정 방향
        public double X, Y, Z;                          // 힘(N) 또는 중력(g 배수)
        public double Pressure;                         // MPa, 양수면 누르는 방향

        static string N(double v) => v.ToString("0.###", CultureInfo.InvariantCulture);

        public string Label
        {
            get
            {
                string f = "면 " + string.Join(", ", Faces);
                switch (Kind)
                {
                    case ConditionKind.Fixed: return $"고정 {Dirs.ToUpperInvariant()} · {f}";
                    case ConditionKind.Force: return $"힘 ({N(X)}, {N(Y)}, {N(Z)}) N · {f}";
                    case ConditionKind.Pressure: return $"압력 {N(Pressure)} MPa · {f}";
                    default: return $"중력 ({N(X)}, {N(Y)}, {N(Z)}) g";
                }
            }
        }
    }

    public sealed class AnalysisSpec
    {
        public string ModelId = "";
        public bool Modal;
        public object Material = "al6061-t6";           // 재료 이름 또는 {E, nu, rho, yield}
        public string MeshLevel = "normal";             // coarse, normal, fine
        public bool Verify = true, Calculix;
        public readonly List<Condition> Conditions = new List<Condition>();

        /// <summary>결과를 바꾸는 조건만 모은 글자. 계산할 때와 지금이 다르면 결과는 옛것이다.</summary>
        public static string ResultKey(bool modal, object material, string meshLevel, IEnumerable<Condition> conditions)
        {
            var s = new AnalysisSpec { Modal = modal, Material = material, MeshLevel = meshLevel };
            // 진동 해석은 하중을 쓰지 않으므로 하중이 바뀌어도 결과는 그대로다
            s.Conditions.AddRange(conditions.Where(c => !modal || c.Kind == ConditionKind.Fixed));
            return s.ToJson();
        }

        public string ToJson()
        {
            var loads = new List<object>();
            foreach (var c in Conditions)
            {
                if (c.Kind == ConditionKind.Force)
                    loads.Add(new Dictionary<string, object> { ["type"] = "force", ["faces"] = c.Faces, ["newton"] = new[] { c.X, c.Y, c.Z } });
                else if (c.Kind == ConditionKind.Pressure)
                    loads.Add(new Dictionary<string, object> { ["type"] = "pressure", ["faces"] = c.Faces, ["mpa"] = c.Pressure });
                else if (c.Kind == ConditionKind.Gravity)
                    loads.Add(new Dictionary<string, object> { ["type"] = "gravity", ["g"] = new[] { c.X, c.Y, c.Z } });
            }
            return Json.Write(new Dictionary<string, object>
            {
                ["model"] = ModelId,
                ["analysis"] = Modal ? "modal" : "static",
                ["material"] = Material,
                ["mesh"] = new Dictionary<string, object> { ["level"] = MeshLevel },
                ["fixed"] = Conditions.Where(c => c.Kind == ConditionKind.Fixed)
                    .Select(c => new Dictionary<string, object> { ["faces"] = c.Faces, ["dirs"] = c.Dirs }).ToArray(),
                ["loads"] = loads,
                ["verify"] = Verify,
                ["ccx"] = Calculix,
            });
        }
    }
}
