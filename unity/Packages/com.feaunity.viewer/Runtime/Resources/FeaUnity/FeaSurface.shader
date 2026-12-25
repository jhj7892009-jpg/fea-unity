// 부품 표면. 면 색(고르기 화면)과 결과 색(응력, 변위)을 모두 그린다.
// 조명 없이 카메라 방향만으로 음영을 주므로 기본 렌더러와 URP에서 똑같이 보인다.
// appdata.value.x = 결과 값, appdata.disp = 변위(mm). _Mode 2에서 안전율 1 미만은 빨간색.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
Shader "FeaUnity/Surface"
{
    Properties
    {
        _Lut ("Result colors", 2D) = "white" {}
        _Mode ("0 face, 1 result, 2 safety", Float) = 0
        _Min ("Min", Float) = 0
        _Max ("Max", Float) = 1
        _Deform ("Deform", Float) = 0
        _LinearSpace ("Linear color space", Float) = 0
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" "Queue"="Geometry" }
        Pass
        {
            Cull Off
            Offset 1, 1
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.0
            #include "UnityCG.cginc"

            sampler2D _Lut;
            float _Mode, _Min, _Max, _Deform, _LinearSpace;

            struct appdata
            {
                float4 vertex : POSITION;
                float4 color : COLOR;
                float2 value : TEXCOORD0;
                float3 disp : TEXCOORD1;
            };

            struct v2f
            {
                float4 pos : SV_POSITION;
                float4 color : COLOR;
                float value : TEXCOORD0;
                float3 eye : TEXCOORD1;
            };

            v2f vert (appdata v)
            {
                v2f o;
                float4 p = float4(v.vertex.xyz + v.disp * _Deform, 1);
                o.pos = UnityObjectToClipPos(p);
                o.eye = UnityObjectToViewPos(p.xyz);
                o.color = v.color;
                o.value = v.value.x;
                return o;
            }

            float4 frag (v2f i) : SV_Target
            {
                float3 n = normalize(cross(ddy(i.eye), ddx(i.eye)));
                float facing = abs(dot(n, normalize(i.eye)));
                float3 c = i.color.rgb;
                float shade = 0.55 + 0.45 * facing;
                if (_Mode > 0.5)
                {
                    float t = saturate((i.value - _Min) / max(_Max - _Min, 1e-20));
                    c = tex2D(_Lut, float2(t, 0.5)).rgb;
                    shade = 0.8 + 0.2 * facing;
                    if (_Mode > 1.5 && i.value < 1) c = float3(0.85, 0.1, 0.1);
                }
                c *= shade;
                if (_LinearSpace > 0.5) c = pow(c, 2.2);
                return float4(c, 1);
            }
            ENDCG
        }
    }
}
