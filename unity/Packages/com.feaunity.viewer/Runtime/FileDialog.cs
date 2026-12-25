// 파일 고르기 창. 편집기에서는 Unity 창, Windows 빌드에서는 Windows 기본 창을 연다.
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
using System;
using System.Runtime.InteropServices;

namespace FeaUnity
{
    public static class FileDialog
    {
        public static bool Available
        {
            get
            {
#if UNITY_EDITOR || UNITY_STANDALONE_WIN
                return true;
#else
                return false;
#endif
            }
        }

        /// <summary>고른 파일 경로, 취소하면 null</summary>
        public static string OpenPart()
        {
#if UNITY_EDITOR
            string p = UnityEditor.EditorUtility.OpenFilePanelWithFilters("부품 파일 열기", "",
                new[] { "CAD 파일", "step,stp,stl", "모든 파일", "*" });
            return string.IsNullOrEmpty(p) ? null : p;
#elif UNITY_STANDALONE_WIN
            const int size = 4096;
            var o = new OpenFileName
            {
                structSize = Marshal.SizeOf(typeof(OpenFileName)),
                filter = "CAD 파일\0*.step;*.stp;*.stl\0모든 파일\0*.*\0\0",
                file = Marshal.AllocHGlobal(size * 2),
                maxFile = size,
                title = "부품 파일 열기",
                flags = 0x00080000 | 0x00001000 | 0x00000800 | 0x00000008,   // 새 모양, 있는 파일만, 작업 폴더 유지
            };
            try
            {
                Marshal.WriteInt16(o.file, 0);
                return GetOpenFileName(o) ? Marshal.PtrToStringUni(o.file) : null;
            }
            finally { Marshal.FreeHGlobal(o.file); }
#else
            return null;
#endif
        }

#if UNITY_STANDALONE_WIN && !UNITY_EDITOR
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        class OpenFileName
        {
            public int structSize;
            public IntPtr owner, instance;
            public string filter, customFilter;
            public int maxCustomFilter, filterIndex;
            public IntPtr file;
            public int maxFile;
            public string fileTitle;
            public int maxFileTitle;
            public string initialDir, title;
            public int flags;
            public short fileOffset, fileExtension;
            public string defaultExtension;
            public IntPtr customData, hook;
            public string templateName;
            public IntPtr reserved;
            public int reserved2, flagsEx;
        }

        [DllImport("comdlg32.dll", CharSet = CharSet.Unicode, EntryPoint = "GetOpenFileNameW")]
        static extern bool GetOpenFileName([In, Out] OpenFileName o);
#endif
    }
}
