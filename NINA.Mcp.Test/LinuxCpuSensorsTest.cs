// SPDX-License-Identifier: MPL-2.0

using NINA.Mcp.Adapter;
using NUnit.Framework;
using System.Runtime.InteropServices;

namespace NINA.Mcp.Test;

[TestFixture]
public class LinuxCpuSensorsTest {
    private string root = null!;

    [SetUp]
    public void SetUp() {
        root = Directory.CreateTempSubdirectory().FullName;
    }

    [TearDown]
    public void TearDown() {
        Directory.Delete(root, true);
    }

    private void Put(string name, string value) {
        var path = Path.Combine(root, name);
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        File.WriteAllText(path, value);
    }

    [Test]
    public void MissingHwmonStillAllowsPackageZone() {
        Put("thermal/thermal_zone0/temp", "37000");
        Put("thermal/thermal_zone0/type", "acpitz");
        Assert.That(LinuxCpuSensors.Read(root, Architecture.X64), Is.Null);
        Assert.That(LinuxCpuSensors.Read(root, Architecture.Arm64), Is.EqualTo(37));
        Assert.That(LinuxCpuSensors.UsePiThrottling(Architecture.Arm64), Is.True);
        Assert.That(LinuxCpuSensors.UsePiThrottling(Architecture.X64), Is.False);

        Put("thermal/thermal_zone0/type", "x86_pkg_temp");
        Assert.That(LinuxCpuSensors.Read(root, Architecture.X64), Is.EqualTo(37));
    }

    [Test]
    public void IntelPrefersPackageThenHottestCore() {
        Put("hwmon/hwmon0/name", "coretemp");
        Put("hwmon/hwmon0/temp1_label", "Core 0");
        Put("hwmon/hwmon0/temp1_input", "43000");
        Put("hwmon/hwmon0/temp2_label", "Core 1");
        Put("hwmon/hwmon0/temp2_input", "49000");
        Put("hwmon/hwmon0/temp3_label", "Package id 0");
        Put("hwmon/hwmon0/temp3_input", "invalid");
        Assert.That(LinuxCpuSensors.Read(root, Architecture.X64), Is.EqualTo(49));

        Put("hwmon/hwmon0/temp3_input", "45100");
        Assert.That(LinuxCpuSensors.Read(root, Architecture.X64), Is.EqualTo(45.1));
    }

    [TestCase("k10temp")]
    [TestCase("zenpower")]
    public void AmdPrefersDieOverControl(string name) {
        Put("hwmon/hwmon0/name", name);
        Put("hwmon/hwmon0/temp1_label", "Tctl");
        Put("hwmon/hwmon0/temp1_input", "70000");
        Assert.That(LinuxCpuSensors.Read(root, Architecture.X64), Is.EqualTo(70));

        Put("hwmon/hwmon0/temp2_label", "Tdie");
        Put("hwmon/hwmon0/temp2_input", "51000");
        Assert.That(LinuxCpuSensors.Read(root, Architecture.X64), Is.EqualTo(51));
    }
}
