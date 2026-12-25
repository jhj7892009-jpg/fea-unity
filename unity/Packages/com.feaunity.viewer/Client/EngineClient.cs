// 엔진 서버에 요청을 보낸다. 오류는 엔진이 만든 한국어 문장 그대로 FeaException이 된다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using System;
using System.Collections.Generic;
using System.Net.Http;
using System.Text;
using System.Threading.Tasks;

namespace FeaUnity.Client
{
    public sealed class EngineClient : IDisposable
    {
        readonly HttpClient http;

        public EngineClient(int port, string token)
        {
            http = new HttpClient(new HttpClientHandler { UseProxy = false })
            {
                BaseAddress = new Uri($"http://127.0.0.1:{port}"),
                Timeout = TimeSpan.FromMinutes(10),
            };
            http.DefaultRequestHeaders.Add("X-Fea-Token", token);
            http.DefaultRequestHeaders.ExpectContinue = false;
        }

        public Task<Json> Health() => Call(HttpMethod.Get, "/health");
        public Task<Json> Materials() => Call(HttpMethod.Get, "/materials");
        public Task<Json> OpenModel(string path) =>
            Call(HttpMethod.Post, "/models", Json.Write(new Dictionary<string, object> { ["path"] = path }));
        public Task<FeaArrays> Preview(string model) => Download($"/models/{model}/preview");
        public async Task<string> Submit(AnalysisSpec spec) =>
            (await Call(HttpMethod.Post, "/jobs", spec.ToJson()).ConfigureAwait(false))["job"].Str();
        public Task<Json> Status(string job) => Call(HttpMethod.Get, "/jobs/" + job);
        public Task<Json> Cancel(string job) => Call(HttpMethod.Delete, "/jobs/" + job);
        public Task<FeaArrays> Result(string job) => Download($"/jobs/{job}/result");

        async Task<Json> Call(HttpMethod verb, string path, string body = null) =>
            Json.Parse(Encoding.UTF8.GetString(await Send(verb, path, body).ConfigureAwait(false)));

        async Task<FeaArrays> Download(string path) =>
            new FeaArrays(await Send(HttpMethod.Get, path, null).ConfigureAwait(false));

        async Task<byte[]> Send(HttpMethod verb, string path, string body)
        {
            using (var q = new HttpRequestMessage(verb, path))
            {
                if (body != null) q.Content = new StringContent(body, Encoding.UTF8, "application/json");
                HttpResponseMessage r;
                try { r = await http.SendAsync(q).ConfigureAwait(false); }
                catch (Exception e) when (e is HttpRequestException || e is TaskCanceledException)
                { throw new FeaException("엔진과 연결이 끊어졌습니다."); }
                using (r)
                {
                    byte[] raw = await r.Content.ReadAsByteArrayAsync().ConfigureAwait(false);
                    if (r.IsSuccessStatusCode) return raw;
                    string text = "";
                    try { text = Json.Parse(Encoding.UTF8.GetString(raw))["error"].Str(); } catch (FormatException) { }
                    throw new FeaException(text != "" ? text : $"엔진 오류 ({(int)r.StatusCode})");
                }
            }
        }

        public void Dispose() => http.Dispose();
    }
}
