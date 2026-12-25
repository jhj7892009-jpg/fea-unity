// 메뉴 'FEA': 바로 쓸 수 있는 씬을 만들고, 엔진 폴더를 연다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace FeaUnity.EditorTools
{
    public static class FeaMenu
    {
        const string ScenePath = "Assets/Scenes/FEA.unity";

        [MenuItem("FEA/FEA 씬 열기")]
        public static void OpenScene()
        {
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            if (File.Exists(ScenePath)) { EditorSceneManager.OpenScene(ScenePath); return; }
            Directory.CreateDirectory("Assets/Scenes");
            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            new GameObject("FEA App").AddComponent<FeaApp>();
            EditorSceneManager.SaveScene(scene, ScenePath);
            if (EditorBuildSettings.scenes.All(s => s.path != ScenePath))
                EditorBuildSettings.scenes = EditorBuildSettings.scenes.Append(new EditorBuildSettingsScene(ScenePath, true)).ToArray();
        }

        [MenuItem("FEA/지금 씬에 FEA 화면 추가")]
        public static void AddToScene()
        {
            var g = new GameObject("FEA App");
            g.AddComponent<FeaApp>();
            Undo.RegisterCreatedObjectUndo(g, "FEA 화면 추가");
            Selection.activeGameObject = g;
        }
    }
}
