// 화면 글꼴, 색, 작은 부품 모음. 외부 그림이나 글꼴 파일 없이 코드로만 만든다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using System.Globalization;
using UnityEngine;

namespace FeaUnity
{
    public sealed class Ui
    {
        public static readonly Color Ink = new Color32(28, 39, 51, 255), Quiet = new Color32(92, 107, 122, 255),
            Panel = new Color32(250, 251, 252, 255), Line = new Color32(214, 221, 228, 255),
            Accent = new Color32(31, 98, 190, 255), Good = new Color32(28, 128, 72, 255),
            Warn = new Color32(176, 96, 0, 255), Bad = new Color32(190, 40, 34, 255);

        public readonly GUIStyle Title, Head, Text, Small, Value, Button, Primary, Field, Toggle, Tab, Tag;
        readonly Texture2D panel, line, accent, white, hover, press, off, dark;
        readonly Font font;
        public readonly float Scale;

        /// <param name="scale">화면 배율. 글꼴을 이 크기로 새로 그리므로 확대해도 흐려지지 않는다.</param>
        public Ui(float scale)
        {
            Scale = scale;
            font = Font.CreateDynamicFontFromOSFont(
                new[] { "Malgun Gothic", "맑은 고딕", "Apple SD Gothic Neo", "Noto Sans CJK KR", "Arial" }, Px(14));
            panel = Flat(Panel); line = Flat(Line); accent = Flat(Accent); white = Flat(Color.white);
            hover = Flat(new Color32(232, 238, 245, 255)); press = Flat(new Color32(206, 220, 238, 255));
            off = Flat(new Color32(238, 241, 244, 255)); dark = Flat(new Color(.11f, .15f, .2f, .88f));

            Title = Label(18, FontStyle.Bold, Ink);
            Head = Label(14, FontStyle.Bold, Ink);
            Text = Label(13, FontStyle.Normal, Ink);
            Small = Label(12, FontStyle.Normal, Quiet);
            Value = Label(20, FontStyle.Bold, Ink);
            Tag = Label(12, FontStyle.Bold, Color.white);
            Tag.normal.background = dark;
            Tag.wordWrap = false;
            Tag.padding = Pad(8, 8, 4, 4);

            Button = Make(white, hover, press, Ink);
            Primary = Make(accent, accent, accent, Color.white);
            Primary.fontStyle = FontStyle.Bold;
            Tab = Make(white, hover, press, Ink);
            Set(Tab.onNormal, accent, Color.white);
            Set(Tab.onHover, accent, Color.white);
            Set(Tab.onActive, accent, Color.white);
            Field = Make(white, white, white, Ink);
            Field.alignment = TextAnchor.MiddleLeft;
            Field.padding = Pad(6, 6, 4, 4);
            Set(Field.focused, white, Accent);
            Field.clipping = TextClipping.Clip;
            Toggle = new GUIStyle(Tab) { margin = Pad(0, 4, 2, 2) };
        }

        public void Release()
        {
            foreach (var t in new[] { panel, line, accent, white, hover, press, off, dark }) Object.Destroy(t);
            Object.Destroy(font);
        }

        public int Px(float v) => Mathf.RoundToInt(v * Scale);
        RectOffset Pad(int l, int r, int t, int b) => new RectOffset(Px(l), Px(r), Px(t), Px(b));
        public GUILayoutOption W(float v) => GUILayout.Width(Px(v));
        public GUILayoutOption H(float v) => GUILayout.Height(Px(v));
        public void Gap(float v) => GUILayout.Space(Px(v));

        static Texture2D Flat(Color c)
        {
            // 테두리가 있는 3x3 그림을 늘려 쓰지 않고 단색으로 두어 어떤 배율에서도 깨지지 않게 한다
            var t = new Texture2D(1, 1, TextureFormat.RGBA32, false) { hideFlags = HideFlags.HideAndDontSave };
            t.SetPixel(0, 0, c);
            t.Apply();
            return t;
        }

        GUIStyle Label(int size, FontStyle style, Color color)
        {
            var s = new GUIStyle { font = font, fontSize = Px(size), fontStyle = style, wordWrap = true, richText = false };
            s.normal.textColor = color;
            s.margin = Pad(0, 0, 2, 2);
            return s;
        }

        GUIStyle Make(Texture2D normal, Texture2D over, Texture2D down, Color color)
        {
            var s = new GUIStyle
            {
                font = font, fontSize = Px(13), alignment = TextAnchor.MiddleCenter, richText = false,
                padding = Pad(8, 8, 5, 5), margin = Pad(0, 4, 2, 2),
            };
            Set(s.normal, normal, color);
            Set(s.hover, over, color);
            Set(s.active, down, color);
            Set(s.focused, normal, color);
            return s;
        }

        static void Set(GUIStyleState s, Texture2D back, Color color) { s.background = back; s.textColor = color; }

        // -------------------------------------------------------------- 그리기 도우미
        public void Panels(Rect r) => GUI.DrawTexture(r, panel);

        public void Rule()
        {
            Gap(8);
            GUI.DrawTexture(GUILayoutUtility.GetRect(1, 1, GUILayout.ExpandWidth(true)), line);
            Gap(8);
        }

        public bool Press(string text, GUIStyle style = null, params GUILayoutOption[] options)
        {
            style = style ?? Button;
            var r = GUILayoutUtility.GetRect(new GUIContent(text), style, options);
            return Press(r, text, style);
        }

        bool Press(Rect r, string text, GUIStyle style)
        {
            Border(r);
            if (!GUI.enabled) GUI.DrawTexture(Inset(r), off);
            return GUI.Button(Inset(r), text, style);
        }

        void Border(Rect r) => GUI.DrawTexture(r, line);
        static Rect Inset(Rect r) => new Rect(r.x + 1, r.y + 1, r.width - 2, r.height - 2);

        public bool Check(string text, bool on, params GUILayoutOption[] options)
        {
            var r = GUILayoutUtility.GetRect(new GUIContent(text), Toggle, options);
            Border(r);
            return GUI.Toggle(Inset(r), on, text, Toggle);
        }

        public int Tabs(int index, string[] names)
        {
            var r = GUILayoutUtility.GetRect(10, Px(28), GUILayout.ExpandWidth(true));
            Border(r);
            float w = (r.width - 1) / names.Length;
            for (int i = 0; i < names.Length; i++)
            {
                var cell = new Rect(r.x + 1 + i * w, r.y + 1, w - 1, r.height - 2);
                if (GUI.Toggle(cell, index == i, names[i], Tab) && index != i) index = i;
            }
            return index;
        }

        public string Input(string text, params GUILayoutOption[] options)
        {
            var r = GUILayoutUtility.GetRect(new GUIContent("0"), Field, options);
            Border(r);
            return GUI.TextField(Inset(r), text, Field);
        }

        /// <summary>이름 + 숫자 칸. 숫자가 아니면 이름이 빨간색이 된다.</summary>
        public string Number(string label, string text)
        {
            var c = GUI.contentColor;
            GUILayout.BeginVertical();
            if (!TryNumber(text, out _)) GUI.contentColor = Bad * 2;
            GUILayout.Label(label, Small);
            GUI.contentColor = c;
            text = Input(text, GUILayout.ExpandWidth(true));
            GUILayout.EndVertical();
            return text;
        }

        public static bool TryNumber(string s, out double v) =>
            double.TryParse((s ?? "").Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out v)
            && !double.IsNaN(v) && !double.IsInfinity(v);

        public float Slider(float v, float min, float max)
        {
            var r = GUILayoutUtility.GetRect(10, Px(18), GUILayout.ExpandWidth(true));
            float knob = Px(10), bar = Px(3);
            int id = GUIUtility.GetControlID(FocusType.Passive);
            var e = Event.current;
            switch (e.GetTypeForControl(id))
            {
                case EventType.MouseDown when GUI.enabled && e.button == 0 && r.Contains(e.mousePosition):
                case EventType.MouseDrag when GUIUtility.hotControl == id:
                    GUIUtility.hotControl = id;
                    v = Mathf.Lerp(min, max, (e.mousePosition.x - r.x - knob / 2) / (r.width - knob));
                    e.Use();
                    break;
                case EventType.MouseUp when GUIUtility.hotControl == id:
                    GUIUtility.hotControl = 0;
                    e.Use();
                    break;
            }
            float k = Mathf.InverseLerp(min, max, v);
            GUI.DrawTexture(new Rect(r.x, r.center.y - bar / 2, r.width, bar), line);
            GUI.DrawTexture(new Rect(r.x, r.center.y - bar / 2, r.width * k, bar), accent);
            GUI.DrawTexture(new Rect(r.x + (r.width - knob) * k, r.y + Px(2), knob, r.height - Px(4)), accent);
            return v;
        }

        public void Progress(float p)
        {
            var r = GUILayoutUtility.GetRect(10, Px(8), GUILayout.ExpandWidth(true));
            GUI.DrawTexture(r, line);
            GUI.DrawTexture(new Rect(r.x, r.y, r.width * Mathf.Clamp01(p), r.height), accent);
        }

        public void Colored(string text, GUIStyle style, Color color)
        {
            var old = style.normal.textColor;
            style.normal.textColor = color;
            GUILayout.Label(text, style);
            style.normal.textColor = old;
        }

        public static string Show(double v, string format = "0.###") => v.ToString(format, CultureInfo.InvariantCulture);
    }
}
