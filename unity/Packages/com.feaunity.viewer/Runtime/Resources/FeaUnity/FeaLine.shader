// 모서리와 메시 선. 표면과 같은 배율로 함께 변형된다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
Shader "FeaUnity/Line"
{
    Properties
    {
        _Color ("Color", Color) = (0.1, 0.12, 0.15, 1)
        _Deform ("Deform", Float) = 0
        _LinearSpace ("Linear color space", Float) = 0
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" "Queue"="Geometry+1" }
        Pass
        {
            Cull Off
            Offset -1, -1
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.0
            #include "UnityCG.cginc"

            float4 _Color;
            float _Deform, _LinearSpace;

            struct appdata
            {
                float4 vertex : POSITION;
                float4 color : COLOR;
                float3 disp : TEXCOORD1;
            };

            struct v2f
            {
                float4 pos : SV_POSITION;
                float4 color : COLOR;
            };

            v2f vert (appdata v)
            {
                v2f o;
                o.pos = UnityObjectToClipPos(float4(v.vertex.xyz + v.disp * _Deform, 1));
                o.color = v.color * _Color;
                return o;
            }

            float4 frag (v2f i) : SV_Target
            {
                float3 c = i.color.rgb;
                if (_LinearSpace > 0.5) c = pow(c, 2.2);
                return float4(c, 1);
            }
            ENDCG
        }
    }
}
