// 이 프로젝트에서만 쓰는 편의 기능: 어떤 씬에서든 Play를 누르면 FEA 화면이 뜬다.
// 다른 프로젝트로 옮길 때는 Packages/com.feaunity.viewer 폴더만 복사하면 되고, 이 파일은 필요 없다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 패키지의 LICENSE.md)
using FeaUnity;
using UnityEngine;

public static class AutoStart
{
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
    static void Begin()
    {
        if (Object.FindFirstObjectByType<FeaApp>() == null) new GameObject("FEA App").AddComponent<FeaApp>();
    }
}
