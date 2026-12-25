// 마우스 광선이 처음 맞는 삼각형을 찾는다 (Moller-Trumbore 방법).
// SPDX-License-Identifier: GPL-3.0-or-later (Unity 예외는 LICENSE.md)
namespace FeaUnity.Client
{
    public static class MeshPick
    {
        /// <summary>맞은 삼각형 번호, 없으면 -1. 좌표는 모두 CAD 좌표(mm).</summary>
        public static int Raycast(float[] xyz, int[] tris, double ox, double oy, double oz, double dx, double dy, double dz)
        {
            int hit = -1;
            double best = double.MaxValue;
            for (int t = 0; t < tris.Length; t += 3)
            {
                int a = 3 * tris[t], b = 3 * tris[t + 1], c = 3 * tris[t + 2];
                double ax = xyz[a], ay = xyz[a + 1], az = xyz[a + 2];
                double e1x = xyz[b] - ax, e1y = xyz[b + 1] - ay, e1z = xyz[b + 2] - az;
                double e2x = xyz[c] - ax, e2y = xyz[c + 1] - ay, e2z = xyz[c + 2] - az;
                double px = dy * e2z - dz * e2y, py = dz * e2x - dx * e2z, pz = dx * e2y - dy * e2x;
                double det = e1x * px + e1y * py + e1z * pz;
                if (det == 0) continue;
                double sx = ox - ax, sy = oy - ay, sz = oz - az;
                double u = (sx * px + sy * py + sz * pz) / det;
                if (u < 0 || u > 1) continue;
                double qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x;
                double v = (dx * qx + dy * qy + dz * qz) / det;
                if (v < 0 || u + v > 1) continue;
                double d = (e2x * qx + e2y * qy + e2z * qz) / det;
                if (d > 0 && d < best) { best = d; hit = t / 3; }
            }
            return hit;
        }
    }
}
