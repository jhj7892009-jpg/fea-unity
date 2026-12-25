// 엔진과 주고받는 JSON. 외부 패키지가 필요 없게 최소 기능만 직접 만들었다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace FeaUnity.Client
{
    /// <summary>JSON 값 하나. 없는 항목을 읽어도 오류 대신 빈 값이 나온다.</summary>
    public sealed class Json
    {
        static readonly Json Empty = new Json(null);
        readonly object v;
        Json(object value) { v = value; }

        public bool IsNull => v == null;
        public Json this[string key] =>
            v is Dictionary<string, Json> d && d.TryGetValue(key, out var x) ? x : Empty;
        public Json this[int i] => v is List<Json> l && i >= 0 && i < l.Count ? l[i] : Empty;
        public IReadOnlyList<Json> Items => v as List<Json> ?? (IReadOnlyList<Json>)Array.Empty<Json>();
        public string Str(string fallback = "") => v as string ?? fallback;
        public double Num(double fallback = 0) => v is double d ? d : fallback;
        public float F(float fallback = 0) => v is double d ? (float)d : fallback;
        public int Int(int fallback = 0) => v is double d ? (int)d : fallback;

        // ---------------------------------------------------------------- 쓰기
        /// <summary>Dictionary, 배열, 문자열, 숫자, bool을 JSON 글자로 바꾼다.</summary>
        public static string Write(object o)
        {
            var sb = new StringBuilder();
            Write(sb, o);
            return sb.ToString();
        }

        static void Write(StringBuilder sb, object o)
        {
            switch (o)
            {
                case null: sb.Append("null"); break;
                case string s: WriteString(sb, s); break;
                case bool b: sb.Append(b ? "true" : "false"); break;
                case IDictionary d:
                    sb.Append('{');
                    bool first = true;
                    foreach (DictionaryEntry e in d)
                    {
                        if (!first) sb.Append(',');
                        first = false;
                        WriteString(sb, (string)e.Key);
                        sb.Append(':');
                        Write(sb, e.Value);
                    }
                    sb.Append('}');
                    break;
                case IEnumerable list:
                    sb.Append('[');
                    bool start = true;
                    foreach (var x in list)
                    {
                        if (!start) sb.Append(',');
                        start = false;
                        Write(sb, x);
                    }
                    sb.Append(']');
                    break;
                // 쉼표를 소수점으로 쓰는 나라에서도 항상 점으로 쓴다
                case IFormattable n: sb.Append(n.ToString(null, CultureInfo.InvariantCulture)); break;
                default: throw new ArgumentException("JSON으로 바꿀 수 없는 값: " + o.GetType());
            }
        }

        static void WriteString(StringBuilder sb, string s)
        {
            sb.Append('"');
            foreach (char c in s)
            {
                if (c == '"' || c == '\\') sb.Append('\\').Append(c);
                else if (c < ' ') sb.Append("\\u").Append(((int)c).ToString("x4"));
                else sb.Append(c);
            }
            sb.Append('"');
        }

        // ---------------------------------------------------------------- 읽기
        public static Json Parse(string text)
        {
            int i = 0;
            var r = Value(text, ref i);
            Skip(text, ref i);
            if (i != text.Length) throw new FormatException("JSON 뒤에 남는 글자가 있습니다.");
            return r;
        }

        static void Skip(string t, ref int i) { while (i < t.Length && char.IsWhiteSpace(t[i])) i++; }

        static void Expect(string t, ref int i, char c)
        {
            Skip(t, ref i);
            if (i >= t.Length || t[i] != c) throw new FormatException($"JSON {i}번째 글자에 '{c}'가 필요합니다.");
            i++;
        }

        static bool Next(string t, ref int i, char c)
        {
            Skip(t, ref i);
            if (i >= t.Length || t[i] != c) return false;
            i++;
            return true;
        }

        static Json Value(string t, ref int i)
        {
            Skip(t, ref i);
            if (i >= t.Length) throw new FormatException("JSON이 중간에 끝났습니다.");
            switch (t[i])
            {
                case '{':
                    i++;
                    var d = new Dictionary<string, Json>();
                    if (Next(t, ref i, '}')) return new Json(d);
                    do
                    {
                        Skip(t, ref i);
                        string key = String(t, ref i);
                        Expect(t, ref i, ':');
                        d[key] = Value(t, ref i);
                    } while (Next(t, ref i, ','));
                    Expect(t, ref i, '}');
                    return new Json(d);
                case '[':
                    i++;
                    var l = new List<Json>();
                    if (Next(t, ref i, ']')) return new Json(l);
                    do l.Add(Value(t, ref i)); while (Next(t, ref i, ','));
                    Expect(t, ref i, ']');
                    return new Json(l);
                case '"': return new Json(String(t, ref i));
                case 't': return Word(t, ref i, "true", true);
                case 'f': return Word(t, ref i, "false", false);
                case 'n': return Word(t, ref i, "null", null);
                default:
                    int s = i;
                    while (i < t.Length && "+-.0123456789eE".IndexOf(t[i]) >= 0) i++;
                    return new Json(double.Parse(t.Substring(s, i - s), NumberStyles.Float, CultureInfo.InvariantCulture));
            }
        }

        static Json Word(string t, ref int i, string word, object value)
        {
            if (string.CompareOrdinal(t, i, word, 0, word.Length) != 0) throw new FormatException("JSON 형식 오류");
            i += word.Length;
            return new Json(value);
        }

        static string String(string t, ref int i)
        {
            Expect(t, ref i, '"');
            var sb = new StringBuilder();
            while (true)
            {
                if (i >= t.Length) throw new FormatException("JSON 문자열이 닫히지 않았습니다.");
                char c = t[i++];
                if (c == '"') return sb.ToString();
                if (c != '\\') { sb.Append(c); continue; }
                c = t[i++];
                switch (c)
                {
                    case 'n': sb.Append('\n'); break;
                    case 't': sb.Append('\t'); break;
                    case 'r': sb.Append('\r'); break;
                    case 'b': sb.Append('\b'); break;
                    case 'f': sb.Append('\f'); break;
                    case 'u':
                        sb.Append((char)int.Parse(t.Substring(i, 4), NumberStyles.HexNumber, CultureInfo.InvariantCulture));
                        i += 4;
                        break;
                    default: sb.Append(c); break;
                }
            }
        }
    }
}
