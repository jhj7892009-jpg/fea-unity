// 엔진이 보내는 배열 파일('FEA1')을 읽는다. 좌표, 변위, 응력처럼 큰 데이터용.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using System;
using System.Collections.Generic;
using System.Text;

namespace FeaUnity.Client
{
    public sealed class FeaArrays
    {
        readonly Dictionary<string, float[]> floats = new Dictionary<string, float[]>();
        readonly Dictionary<string, int[]> ints = new Dictionary<string, int[]>();

        public FeaArrays(byte[] raw)
        {
            if (raw.Length < 8 || Encoding.ASCII.GetString(raw, 0, 4) != "FEA1")
                throw new FormatException("엔진 결과 파일이 아닙니다.");
            int headLength = BitConverter.ToInt32(raw, 4), data = 8 + headLength;
            foreach (var a in Json.Parse(Encoding.UTF8.GetString(raw, 8, headLength))["arrays"].Items)
            {
                int n = a["rows"].Int() * a["cols"].Int(), at = data + a["offset"].Int();
                Array dst;
                if (a["type"].Str() == "f4") dst = floats[a["name"].Str()] = new float[n];
                else dst = ints[a["name"].Str()] = new int[n];
                Buffer.BlockCopy(raw, at, dst, 0, n * 4);
            }
        }

        public bool Has(string name) => floats.ContainsKey(name) || ints.ContainsKey(name);
        public float[] Floats(string name) => floats[name];
        public int[] Ints(string name) => ints[name];
    }
}
