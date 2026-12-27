// FEA 화면 전체. 왼쪽: 파일-재료-조건-계산, 가운데: 3D, 오른쪽: 결과.
// 이 컴포넌트를 빈 오브젝트에 붙이고 Play를 누르면 된다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using FeaUnity.Client;
using UnityEngine;

namespace FeaUnity
{
    [AddComponentMenu("FEA/FEA App")]
    public sealed class FeaApp : MonoBehaviour
    {
        [Tooltip("engine 폴더. 비워 두면 프로젝트 옆에서 자동으로 찾는다.")]
        public string engineFolder = "";
        [Tooltip("Python 실행 파일. 비워 두면 engine/.venv 를 쓴다.")]
        public string pythonPath = "";
        [Tooltip("화면 배율. 0이면 모니터에 맞춘다.")]
        public float uiScale = 0;

        const float LeftWidth = 340, RightWidth = 300;
        static readonly Vector3 Stage = new Vector3(0, -500, 0);        // 카메라가 보는 거리(200) 밖이라 다른 오브젝트와 섞이지 않는다
        static readonly string[] LevelIds = { "coarse", "normal", "fine" };

        // 엔진과 모델
        EngineProcess engine;
        ModelView view;
        OrbitCamera orbit;
        GameObject stage;
        Ui ui;
        string status = "엔진을 켜는 중", error = "", folder;
        bool busy, quitting, hasCalculix;
        List<Json> materials = new List<Json>();
        Json model;
        string path = "";

        // 조건 입력
        readonly HashSet<int> selected = new HashSet<int>();
        readonly AnalysisSpec spec = new AnalysisSpec();
        int materialIndex, level = 1, analysis;
        readonly string[] custom = { "2300", "0.35", "1.24", "40" };    // E, 푸아송비, 밀도, 강도 (직접 입력용)
        bool fixX = true, fixY = true, fixZ = true;
        readonly string[] force = { "0", "0", "-100" }, gravity = { "0", "0", "-1" };
        string pressure = "1";

        // 계산과 결과
        string job;
        float progress;
        Json summary;
        FeaArrays result;
        bool resultIsModal, resultView, animate, stale;
        int field, mode;
        float deform = 1, range = 1, autoScale = 1;
        double yieldStress;
        string resultKey = "";                                          // 지금 결과를 계산했을 때의 조건
        Texture2D legend, legendSafety;

        Vector2 leftScroll, rightScroll, dragStart, lastMouse;
        bool dragging;
        readonly Queue<Action> later = new Queue<Action>();             // 화면을 그리는 중에는 상태를 바꾸지 않는다

        // ================================================================ 시작과 끝
        void Awake()
        {
            Application.runInBackground = true;                         // 다른 창을 보는 동안에도 진행 상황을 받는다
            stage = new GameObject("FEA 모델");
            stage.transform.position = Stage;
            var body = new GameObject("부품");
            body.transform.SetParent(stage.transform, false);
            view = body.AddComponent<ModelView>();

            var cam = new GameObject("FEA 카메라", typeof(Camera));
            orbit = cam.AddComponent<OrbitCamera>();
            orbit.Home = Stage;
            orbit.Camera.depth = 50;
            orbit.ResetView();
            legend = ColorMap.Texture(false, false);
            legendSafety = ColorMap.Texture(true, false);
        }

        async void Start()
        {
            try
            {
                string data = Application.dataPath;
                folder = EngineProcess.FindFolder(new[]
                {
                    engineFolder, Environment.GetEnvironmentVariable("FEA_ENGINE"),
                    Path.Combine(data, "..", "..", "engine"), Path.Combine(data, "..", "engine"),
                });
                if (folder == null)
                    throw new FeaException("engine 폴더를 찾지 못했습니다. FEA App의 Engine Folder에 경로를 넣어 주세요.");
                var started = await EngineProcess.StartAsync(folder, pythonPath);
                if (quitting || this == null) { started.Dispose(); return; }    // 켜지는 동안 Play를 멈춘 경우
                engine = started;
                materials = (await engine.Client.Materials())["materials"].Items.ToList();
                hasCalculix = (await engine.Client.Health())["ccx"].Str() != "";
                status = "파일을 열어 주세요";
            }
            catch (FeaException e) { status = "엔진 꺼짐"; error = e.Message; }
        }

        void OnDestroy()
        {
            quitting = true;
            engine?.Dispose();
            ui?.Release();
            foreach (var o in new UnityEngine.Object[] { legend, legendSafety, stage, orbit != null ? orbit.gameObject : null })
                if (o != null) Destroy(o);
        }

        /// <summary>엔진 작업을 실행하고, 실패하면 이유를 화면에 보여 준다.</summary>
        async void Run(Func<Task> work)
        {
            if (busy || engine == null) return;
            busy = true;
            error = "";
            try { await work(); }
            catch (FeaException e) { if (!quitting) error = e.Message; }
            catch (Exception e) { if (!quitting) { error = "화면 오류: " + e.Message; Debug.LogException(e); } }
            finally { busy = false; }
        }

        // ================================================================ 동작
        async Task Open(string file)
        {
            status = "형상을 읽는 중";
            try
            {
                var m = await engine.Client.OpenModel(file.Trim().Trim('"'));
                var preview = await engine.Client.Preview(m["id"].Str());
                if (quitting) return;
                model = m;
                path = file;
                spec.ModelId = m["id"].Str();
                spec.Conditions.Clear();
                selected.Clear();
                summary = null; result = null; resultView = false; stale = false;
                view.SetModel(preview, m["bbox"]);
                orbit.ResetView();
                Repaint();
            }
            finally { status = model == null ? "파일을 열어 주세요" : ""; }
        }

        async Task Solve()
        {
            spec.Modal = analysis == 1;
            spec.MeshLevel = LevelIds[level];
            spec.Material = MaterialValue(out double strength);
            string key = CurrentKey();
            progress = 0;
            status = "계산을 맡기는 중";
            try
            {
                job = await engine.Client.Submit(spec);
                Json s;
                while (true)
                {
                    s = await engine.Client.Status(job);
                    if (quitting) return;
                    progress = s["progress"].F();
                    status = s["message"].Str();
                    string state = s["state"].Str();
                    if (state == "done") break;
                    if (state == "cancelled") return;
                    if (state == "failed") throw new FeaException(s["message"].Str());
                    await Task.Delay(150);
                }
                var r = await engine.Client.Result(job);
                if (quitting) return;
                summary = s["summary"];
                result = r;
                resultIsModal = spec.Modal;
                yieldStress = strength;                                 // 실패하거나 취소하면 전 결과의 강도를 그대로 둔다
                if (yieldStress <= 0 && field == 2) field = 0;          // 강도가 없으면 안전율 탭도 없다
                resultView = true; stale = false; resultKey = key;
                mode = 0; deform = 1; range = 1;
                animate = resultIsModal;
                view.SetResult(r);
                ShowField();
            }
            finally { job = null; status = ""; }
        }

        object MaterialValue(out double strength)
        {
            if (materialIndex < materials.Count)
            {
                strength = materials[materialIndex]["yield"].Num();
                return materials[materialIndex]["id"].Str();
            }
            var v = new double[4];
            for (int i = 0; i < 4; i++)
                if (!Ui.TryNumber(custom[i], out v[i])) throw new FeaException("재료 값을 숫자로 넣어 주세요.");
            strength = v[3];
            if (strength < 0) throw new FeaException("강도는 0보다 커야 합니다. 모르면 0을 넣으세요. 그러면 안전율은 나오지 않습니다.");
            return new Dictionary<string, object>
            { ["name"] = "직접 입력", ["E"] = v[0], ["nu"] = v[1], ["rho"] = v[2], ["yield"] = v[3] };
        }

        void Add(Condition c)
        {
            if (c.Kind != ConditionKind.Gravity) c.Faces = selected.OrderBy(x => x).ToArray();
            spec.Conditions.Add(c);
            selected.Clear();
            Repaint();
        }

        /// <summary>지금 화면에 넣은 조건. 재료 값이 숫자가 아니면 어떤 결과와도 맞지 않는다.</summary>
        string CurrentKey()
        {
            try { return AnalysisSpec.ResultKey(analysis == 1, MaterialValue(out _), LevelIds[level], spec.Conditions); }
            catch (FeaException) { return null; }
        }

        /// <summary>면 색과 하중 화살표를 지금 조건에 맞춘다.</summary>
        void Repaint()
        {
            var fixedFaces = new HashSet<int>();
            var loadFaces = new HashSet<int>();
            foreach (var c in spec.Conditions) (c.Kind == ConditionKind.Fixed ? fixedFaces : loadFaces).UnionWith(c.Faces);
            view.PaintFaces(f =>
                selected.Contains(f) ? new Color32(255, 196, 40, 255) :
                fixedFaces.Contains(f) ? new Color32(74, 134, 214, 255) :
                loadFaces.Contains(f) ? new Color32(232, 128, 112, 255) : new Color32(200, 208, 217, 255));

            var centers = model["faces"].Items.ToDictionary(f => f["id"].Int(), f => Cad.ToUnity(f["center"]));
            view.SetArrows(spec.Conditions.Where(c => c.Kind == ConditionKind.Force)
                .SelectMany(c => c.Faces.Select(f => (centers[f], Cad.ToUnity(c.X, c.Y, c.Z)))));
        }

        /// <summary>고른 결과 종류를 표면 색과 변형에 반영한다.</summary>
        void ShowField()
        {
            float[] disp = result.Floats(resultIsModal ? $"mode{mode + 1}" : "disp");
            var size = new float[disp.Length / 3];
            float largest = 1e-20f;
            for (int i = 0; i < size.Length; i++)
            {
                size[i] = Mathf.Sqrt(disp[3 * i] * disp[3 * i] + disp[3 * i + 1] * disp[3 * i + 1] + disp[3 * i + 2] * disp[3 * i + 2]);
                largest = Mathf.Max(largest, size[i]);
            }
            autoScale = 0.08f * view.Diagonal / largest;                // 가장 많이 움직인 곳이 대각선의 8%로 보이게
            view.SetDisplacement(disp);
            if (resultIsModal || field == 1) view.SetValues(size, false);
            else if (field == 0) view.SetValues(result.Floats("vm"), false);
            else view.SetValues(result.Floats("vm").Select(s => Mathf.Min((float)yieldStress / Mathf.Max(s, 1e-9f), 1000)).ToArray(), true);
            ApplyRange();
        }

        float RangeMax => field == 2 && !resultIsModal ? 5 : Mathf.Max(view.ValueMax * range, 1e-20f);
        void ApplyRange() => view.SetRange(0, RangeMax);

        void Update()
        {
            while (later.Count > 0) later.Dequeue()();
            stale = result != null && CurrentKey() != resultKey;        // 되돌리면 경고도 사라진다
            if (view.ShowingResult)
            {
                float wave = !animate ? 1 : resultIsModal ? Mathf.Sin(Time.time * 4) : 0.5f - 0.5f * Mathf.Cos(Time.time * 2.5f);
                view.SetDeform(autoScale * deform * wave);
            }
            if (engine != null && !engine.Running && error == "" && !quitting)
                error = "엔진이 꺼졌습니다. Play를 다시 눌러 주세요.";
        }

        // ================================================================ 화면
        float Scale => uiScale > 0 ? uiScale : Mathf.Clamp(Mathf.Min(Screen.width / 1280f, Screen.height / 720f), 0.75f, 3f);

        void OnGUI()
        {
            float s = Scale, w = Screen.width, h = Screen.height;
            if (ui == null || Mathf.Abs(ui.Scale - s) > 0.01f)
            {
                ui?.Release();
                ui = new Ui(s);
            }
            float left = ui.Px(LeftWidth), right = ui.Px(RightWidth), edge = ui.Px(14);
            var center = new Rect(left, 0, Mathf.Max(w - left - right, 50), h);
            orbit.Camera.rect = new Rect(center.x / w, 0, center.width / w, 1);

            var skin = GUI.skin.settings;                               // 흰 입력 칸에서 커서가 보이게 (끝나면 되돌림)
            Color oldCursor = skin.cursorColor, oldSelection = skin.selectionColor;
            skin.cursorColor = Ui.Ink;
            skin.selectionColor = new Color(.55f, .73f, .95f);

            if (Event.current.type == EventType.Repaint) DrawLabels(center);
            ui.Panels(new Rect(0, 0, left, h));
            ui.Panels(new Rect(w - right, 0, right, h));

            GUILayout.BeginArea(new Rect(edge, edge, left - edge * 1.3f, h - edge));
            leftScroll = GUILayout.BeginScrollView(leftScroll, false, false, GUIStyle.none, GUI.skin.verticalScrollbar);
            DrawInputs();
            GUILayout.EndScrollView();
            GUILayout.EndArea();

            GUILayout.BeginArea(new Rect(w - right + edge, edge, right - edge * 1.3f, h - edge));
            rightScroll = GUILayout.BeginScrollView(rightScroll, false, false, GUIStyle.none, GUI.skin.verticalScrollbar);
            DrawResults();
            GUILayout.EndScrollView();
            GUILayout.EndArea();

            skin.cursorColor = oldCursor;
            skin.selectionColor = oldSelection;
            HandleMouse(center);
        }

        // ---------------------------------------------------------------- 왼쪽: 입력
        void DrawInputs()
        {
            bool ready = engine != null && !busy;
            GUILayout.Label("FEA 구조 해석", ui.Title);
            if (status != "") GUILayout.Label(status, ui.Small);
            if (error != "") ui.Colored(error, ui.Text, Ui.Bad);
            ui.Rule();

            // 1. 파일
            GUILayout.Label("1. 부품 파일", ui.Head);
            GUI.enabled = ready;
            path = ui.Input(path, GUILayout.ExpandWidth(true));
            GUILayout.BeginHorizontal();
            if (FileDialog.Available && ui.Press("찾아보기"))
                later.Enqueue(() => { string p = FileDialog.OpenPart(); if (p != null) Run(() => Open(p)); });
            if (ui.Press("열기")) later.Enqueue(() => Run(() => Open(path)));
            if (ui.Press("예제 브래킷")) later.Enqueue(() => Run(() => Open(Path.Combine(folder, "examples", "bracket.step"))));
            GUILayout.EndHorizontal();
            if (model != null)
            {
                Json lo = model["bbox"][0], hi = model["bbox"][1];
                GUILayout.Label($"{model["name"].Str()}\n크기 " +
                    string.Join(" × ", Enumerable.Range(0, 3).Select(i => Ui.Show(hi[i].Num() - lo[i].Num(), "0.#"))) +
                    $" mm, 부피 {Ui.Show(model["volume"].Num() / 1000, "0.##")} cm³", ui.Small);
                GUILayout.Label("크기가 다르면 CAD의 단위를 확인하세요.", ui.Small);
            }
            ui.Rule();

            // 2. 재료
            GUILayout.Label("2. 재료", ui.Head);
            for (int i = 0; i <= materials.Count; i++)
            {
                string name = i < materials.Count ? materials[i]["name"].Str() : "직접 입력 (3D프린팅 재료 등)";
                if (ui.Check(name, materialIndex == i, GUILayout.ExpandWidth(true)) && materialIndex != i)
                    materialIndex = i;
            }
            if (materialIndex < materials.Count)
            {
                var m = materials[materialIndex];
                GUILayout.Label($"E {Ui.Show(m["E"].Num() / 1000)} GPa, 푸아송비 {Ui.Show(m["nu"].Num())}, " +
                                $"밀도 {Ui.Show(m["rho"].Num())} g/cm³, 항복강도 {Ui.Show(m["yield"].Num())} MPa", ui.Small);
            }
            else
            {
                GUILayout.BeginHorizontal();
                custom[0] = ui.Number("E (MPa)", custom[0]);
                custom[1] = ui.Number("푸아송비", custom[1]);
                GUILayout.EndHorizontal();
                GUILayout.BeginHorizontal();
                custom[2] = ui.Number("밀도 (g/cm³)", custom[2]);
                custom[3] = ui.Number("강도 (MPa)", custom[3]);
                GUILayout.EndHorizontal();
                GUILayout.Label("칸의 숫자는 예시입니다. 쓰는 재료의 시험값으로 바꾸세요.", ui.Small);
            }
            ui.Rule();

            // 3. 조건
            GUILayout.Label("3. 고정과 하중", ui.Head);
            bool picked = selected.Count > 0;
            GUILayout.Label(model == null ? "파일을 열면 면을 고를 수 있습니다." :
                view.ShowingResult ? "오른쪽에서 '조건 보기'를 누르면 면을 고를 수 있습니다." :
                picked ? "고른 면: " + string.Join(", ", selected.OrderBy(x => x)) : "3D에서 면을 클릭해 고르세요. 여러 개도 됩니다.", ui.Small);

            GUI.enabled = ready && picked;
            GUILayout.BeginHorizontal();
            fixX = ui.Check("X", fixX, ui.W(34));
            fixY = ui.Check("Y", fixY, ui.W(34));
            fixZ = ui.Check("Z", fixZ, ui.W(34));
            string dirs = (fixX ? "x" : "") + (fixY ? "y" : "") + (fixZ ? "z" : "");
            if (ui.Press("고른 면 고정") && dirs != "")
                later.Enqueue(() => Add(new Condition { Kind = ConditionKind.Fixed, Dirs = dirs }));
            GUILayout.EndHorizontal();

            Triple("힘 (N)", force, "힘 추가", v => new Condition { Kind = ConditionKind.Force, X = v[0], Y = v[1], Z = v[2] });
            GUILayout.BeginHorizontal();
            pressure = ui.Number("압력 (MPa), 양수면 누름", pressure);
            if (Bottom("압력 추가") && Ui.TryNumber(pressure, out double mpa))
                later.Enqueue(() => Add(new Condition { Kind = ConditionKind.Pressure, Pressure = mpa }));
            GUILayout.EndHorizontal();
            GUI.enabled = ready && model != null;
            Triple("중력·가속도 (g)", gravity, "중력 추가", v => new Condition { Kind = ConditionKind.Gravity, X = v[0], Y = v[1], Z = v[2] });

            GUI.enabled = ready;
            ui.Gap(4);
            for (int i = 0; i < spec.Conditions.Count; i++)
            {
                var c = spec.Conditions[i];
                GUILayout.BeginHorizontal();
                ui.Colored(c.Label, ui.Text, c.Kind == ConditionKind.Fixed ? Ui.Accent : Ui.Bad);
                if (ui.Press("삭제", null, ui.W(46))) later.Enqueue(() => { spec.Conditions.Remove(c); Repaint(); });
                GUILayout.EndHorizontal();
            }
            ui.Rule();

            // 4. 계산
            GUILayout.Label("4. 계산", ui.Head);
            analysis = ui.Tabs(analysis, new[] { "응력·변형", "고유진동수" });
            ui.Gap(4);
            level = ui.Tabs(level, new[] { "거칠게", "보통", "촘촘하게" });
            ui.Gap(4);
            if (analysis == 0)
            {
                GUILayout.BeginHorizontal();
                spec.Verify = ui.Check("메시 비교", spec.Verify);
                if (hasCalculix) spec.Calculix = ui.Check("CalculiX 검산", spec.Calculix);
                GUILayout.EndHorizontal();
            }
            else GUILayout.Label("하중은 쓰지 않습니다. 고정이 없으면 공중에 뜬 상태로 계산합니다.", ui.Small);
            string missing = model == null ? "파일을 먼저 여세요." : analysis == 1 ? "" :
                !spec.Conditions.Any(c => c.Kind == ConditionKind.Fixed) ? "고정한 면이 없습니다." :
                !spec.Conditions.Any(c => c.Kind != ConditionKind.Fixed) ? "하중이 없습니다." : "";
            if (job != null)
            {
                GUI.enabled = true;
                ui.Progress(progress);
                GUILayout.Label(status, ui.Small);
                string running = job;
                if (ui.Press("취소", null, GUILayout.ExpandWidth(true)))
                    later.Enqueue(async () => { try { await engine.Client.Cancel(running); } catch (FeaException) { } });
            }
            else
            {
                GUI.enabled = ready && missing == "";
                if (ui.Press("계산 시작", ui.Primary, GUILayout.ExpandWidth(true), ui.H(34)))
                    later.Enqueue(() => Run(Solve));
                if (missing != "") GUILayout.Label(missing, ui.Small);
            }
            GUI.enabled = true;
            ui.Gap(20);
        }

        void Triple(string label, string[] v, string button, Func<double[], Condition> make)
        {
            GUILayout.Label(label, ui.Small);
            GUILayout.BeginHorizontal();
            for (int i = 0; i < 3; i++) v[i] = ui.Number("XYZ".Substring(i, 1), v[i]);
            if (Bottom(button))
            {
                var n = new double[3];
                bool ok = Enumerable.Range(0, 3).All(i => Ui.TryNumber(v[i], out n[i]));
                if (ok && n.Any(x => x != 0)) later.Enqueue(() => Add(make(n)));
            }
            GUILayout.EndHorizontal();
        }

        bool Bottom(string text)                                        // 숫자 칸과 아래쪽을 맞춘 버튼
        {
            GUILayout.BeginVertical(ui.W(80));
            GUILayout.Label(" ", ui.Small);
            bool hit = ui.Press(text, null, GUILayout.ExpandWidth(true));
            GUILayout.EndVertical();
            return hit;
        }

        // ---------------------------------------------------------------- 오른쪽: 결과
        void DrawResults()
        {
            GUILayout.Label("결과", ui.Title);
            if (summary == null)
            {
                GUILayout.Label("왼쪽 순서대로 채우고 계산을 시작하면 여기에 결과가 나옵니다.", ui.Text);
                ui.Rule();
                Help();
                return;
            }
            if (stale) ui.Colored("조건이 바뀌었습니다. 다시 계산해야 맞는 결과가 나옵니다.", ui.Text, Ui.Warn);
            int show = ui.Tabs(resultView ? 1 : 0, new[] { "조건 보기", "결과 보기" });
            if (show != (resultView ? 1 : 0))
                later.Enqueue(() => { resultView = show == 1; view.ShowResult(resultView); if (resultView) ShowField(); });
            ui.Rule();

            if (resultIsModal) DrawModes(); else DrawStatic();

            ui.Rule();
            GUILayout.Label($"변형 {Ui.Show(autoScale * deform, autoScale * deform < 10 ? "0.##" : "0")}배로 과장해서 표시", ui.Small);
            deform = ui.Slider(deform, 0, 2);
            GUILayout.BeginHorizontal();
            animate = ui.Check("움직임", animate);
            bool wire = ui.Check("메시 선", view.Wireframe);
            if (wire != view.Wireframe) view.Wireframe = wire;
            GUILayout.EndHorizontal();
            ui.Rule();

            GUILayout.Label("자동 점검", ui.Head);
            foreach (var c in summary["checks"].Items)
            {
                string l = c["level"].Str();
                ui.Colored((l == "ok" ? "통과  " : l == "warn" ? "주의  " : "실패  ") + c["text"].Str(), ui.Text,
                    l == "ok" ? Ui.Good : l == "warn" ? Ui.Warn : Ui.Bad);
            }
            ui.Gap(6);
            GUILayout.Label($"{summary["material"].Str()}, {Ui.Show(summary["mass_g"].Num(), "0.#")} g\n" +
                $"자유도 {summary["dof"].Int():N0}, 요소 {summary["elements"].Int():N0}개\n" +
                $"계산 {Ui.Show(summary["seconds"]["total"].Num(), "0.#")}초", ui.Small);
            ui.Rule();
            Help();
        }

        void DrawStatic()
        {
            int f = ui.Tabs(field, yieldStress > 0 ? new[] { "응력", "변위", "안전율" } : new[] { "응력", "변위" });
            if (f != field) later.Enqueue(() => { field = f; range = 1; if (view.ShowingResult) ShowField(); });
            ui.Gap(6);
            if (field == 0)
            {
                GUILayout.Label($"{Ui.Show(summary["max_vm_mpa"].Num(), "0.0")} MPa", ui.Value);
                GUILayout.Label("최대 폰미세스 응력", ui.Small);
                GUILayout.Label($"고정면 옆을 뺀 최대 {Ui.Show(summary["max_vm_away_mpa"].Num(), "0.0")} MPa", ui.Text);
            }
            else if (field == 1)
            {
                GUILayout.Label($"{Ui.Show(summary["max_disp_mm"].Num(), "0.####")} mm", ui.Value);
                GUILayout.Label("최대 변위", ui.Small);
            }
            else
            {
                double n = summary["safety"].Num();
                ui.Colored(Ui.Show(n, "0.00"), ui.Value, n < 1 ? Ui.Bad : Ui.Ink);
                GUILayout.Label("최소 안전율 (항복강도 ÷ 최대 응력)", ui.Small);
                GUILayout.Label($"고정면 옆을 빼면 {Ui.Show(summary["safety_away"].Num(), "0.00")}", ui.Text);
            }
            DrawLegend(field == 2 ? legendSafety : legend, field == 0 ? "MPa" : field == 1 ? "mm" : "");
            if (field != 2)
            {
                GUILayout.Label("색 상한 줄이기 (낮은 값을 자세히 보기)", ui.Small);
                float r = ui.Slider(range, 0.1f, 1);
                if (r != range) { range = r; if (view.ShowingResult) ApplyRange(); }
            }
        }

        void DrawModes()
        {
            GUILayout.Label("진동수를 누르면 흔들리는 모양을 봅니다.", ui.Small);
            var f = summary["frequencies_hz"].Items;
            for (int i = 0; i < f.Count; i++)
            {
                int k = i;
                if (ui.Check($"{i + 1}차   {Ui.Show(f[i].Num(), "0.0")} Hz", mode == i, GUILayout.ExpandWidth(true)) && mode != i)
                    later.Enqueue(() => { mode = k; if (view.ShowingResult) ShowField(); });
            }
            GUILayout.Label("모양의 크기는 의미가 없고, 어디가 많이 움직이는지만 봅니다.", ui.Small);
        }

        void DrawLegend(Texture2D t, string unit)
        {
            ui.Gap(6);
            var r = GUILayoutUtility.GetRect(10, ui.Px(14), GUILayout.ExpandWidth(true));
            GUI.DrawTexture(r, t);
            float max = RangeMax;
            GUILayout.BeginHorizontal();
            GUILayout.Label("0", ui.Small);
            GUILayout.FlexibleSpace();
            GUILayout.Label(Ui.Show(max / 2, "G3"), ui.Small);
            GUILayout.FlexibleSpace();
            GUILayout.Label($"{Ui.Show(max, "G3")} {unit}" + (range < 1 || field == 2 ? " 이상" : ""), ui.Small);
            GUILayout.EndHorizontal();
            if (field == 2) ui.Colored("빨간 곳은 안전율 1 미만", ui.Small, Ui.Bad);
        }

        void Help()
        {
            GUILayout.Label("마우스", ui.Head);
            GUILayout.Label("왼쪽 클릭: 면 고르기, 해제\n오른쪽 끌기: 돌리기\n가운데 끌기: 옮기기\n휠: 확대, 축소", ui.Small);
            if (ui.Press("시점 처음으로")) later.Enqueue(orbit.ResetView);
        }

        // ---------------------------------------------------------------- 가운데: 3D 위 글자와 마우스
        void DrawLabels(Rect center)
        {
            if (model == null) return;
            // 축 방향 표시: 화면 왼쪽 아래
            var o = new Vector2(center.x + ui.Px(56), center.yMax - ui.Px(56));
            DrawAxis(o, Cad.ToUnity(1, 0, 0), "X", new Color32(200, 50, 45, 255));
            DrawAxis(o, Cad.ToUnity(0, 1, 0), "Y", new Color32(35, 135, 70, 255));
            DrawAxis(o, Cad.ToUnity(0, 0, 1), "Z", new Color32(40, 90, 200, 255));

            if (!view.ShowingResult || resultIsModal) return;
            Vector3 p = orbit.Camera.WorldToScreenPoint(view.MaxPoint);
            if (p.z <= 0) return;
            string text = field == 0 ? $"최대 {Ui.Show(view.PeakValue, "0.0")} MPa" :
                field == 1 ? $"최대 {Ui.Show(view.PeakValue, "0.####")} mm" : $"최소 안전율 {Ui.Show(view.PeakValue, "0.00")}";
            var at = new Vector2(p.x, Screen.height - p.y);
            var size = ui.Tag.CalcSize(new GUIContent(text));
            float x = Mathf.Clamp(at.x + ui.Px(12), center.x + 4, center.xMax - size.x - 4);
            ui.Tag.Draw(new Rect(x, at.y - size.y - ui.Px(8), size.x, size.y), text, false, false, false, false);
            Dot(at, ui.Px(6), Ui.Ink);
        }

        static void Dot(Vector2 at, float size, Color color) =>
            GUI.DrawTexture(new Rect(at.x - size / 2, at.y - size / 2, size, size), Texture2D.whiteTexture,
                ScaleMode.StretchToFill, true, 0, color, 0, 0);

        void DrawAxis(Vector2 origin, Vector3 axis, string label, Color color)
        {
            Vector3 d = orbit.Camera.transform.InverseTransformDirection(axis);
            var dir = new Vector2(d.x, -d.y);                           // 화면은 아래쪽이 +y
            for (int i = 0; i <= 24; i++) Dot(origin + dir * ui.Px(34) * (i / 24f), ui.Px(2), color);
            var old = ui.Head.normal.textColor;
            ui.Head.normal.textColor = color;
            var end = origin + dir * ui.Px(46);
            ui.Head.Draw(new Rect(end.x - ui.Px(5), end.y - ui.Px(9), ui.Px(20), ui.Px(20)), label, false, false, false, false);
            ui.Head.normal.textColor = old;
        }

        void HandleMouse(Rect center)
        {
            var e = Event.current;
            Vector2 moved = e.mousePosition - lastMouse;
            if (e.type == EventType.MouseDown && center.Contains(e.mousePosition))
            {
                GUIUtility.keyboardControl = 0;                         // 숫자 칸 입력 끝내기
                dragging = true;
                dragStart = lastMouse = e.mousePosition;
                e.Use();
            }
            else if (e.type == EventType.MouseDrag && dragging)
            {
                lastMouse = e.mousePosition;
                if (e.button == 1) orbit.Rotate(moved);
                else if (e.button == 2) orbit.Pan(moved);
                e.Use();
            }
            else if (e.type == EventType.ScrollWheel && center.Contains(e.mousePosition))
            {
                orbit.Zoom(e.delta.y);
                e.Use();
            }
            else if (e.rawType == EventType.MouseUp && dragging)
            {
                dragging = false;
                if (e.button != 0 || (e.mousePosition - dragStart).magnitude > 5 || model == null || busy || view.ShowingResult) return;
                var pixel = new Vector3(e.mousePosition.x, Screen.height - e.mousePosition.y);
                later.Enqueue(() =>
                {
                    int f = view.PickFace(orbit.Camera.ScreenPointToRay(pixel));
                    if (f < 0) return;
                    if (!selected.Remove(f)) selected.Add(f);
                    Repaint();
                });
            }
        }
    }
}
