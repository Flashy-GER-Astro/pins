// SPDX-License-Identifier: MPL-2.0

using System.Globalization;
using System.Runtime.InteropServices;

namespace NINA.Mcp.Adapter;

internal static class LinuxCpuSensors {
    internal static bool UsePiThrottling(Architecture architecture) => architecture != Architecture.X64;

    internal static double? Read(string root, Architecture architecture) {
        if (architecture != Architecture.X64) {
            return Temperature(Path.Combine(root, "thermal", "thermal_zone0", "temp"));
        }

        double? control = null;
        double? hottestCore = null;
        foreach (var chip in Entries(Path.Combine(root, "hwmon"), "hwmon*")) {
            var name = Text(Path.Combine(chip, "name"));
            if (name is not ("coretemp" or "k10temp" or "zenpower")) {
                continue;
            }

            foreach (var file in Entries(chip, "temp*_label")) {
                var label = Text(file);
                if (Temperature(file[..^5] + "input") is not double value) {
                    continue;
                }

                if (name == "coretemp") {
                    if (label.StartsWith("Package id", StringComparison.Ordinal)) {
                        return value;
                    }

                    if (label.StartsWith("Core ", StringComparison.Ordinal)) {
                        hottestCore = Math.Max(hottestCore ?? value, value);
                    }
                } else if (label == "Tdie") {
                    return value;
                } else if (label == "Tctl") {
                    control ??= value;
                }
            }
        }

        foreach (var zone in Entries(Path.Combine(root, "thermal"), "thermal_zone*")) {
            if (Text(Path.Combine(zone, "type")) == "x86_pkg_temp" &&
                Temperature(Path.Combine(zone, "temp")) is double temperature) {
                return temperature;
            }
        }

        return control ?? hottestCore;
    }

    private static IEnumerable<string> Entries(string path, string pattern) {
        try {
            return Directory.GetFileSystemEntries(path, pattern).Order(StringComparer.Ordinal);
        } catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) {
            return [];
        }
    }

    private static string Text(string path) {
        try {
            return File.ReadAllText(path).Trim();
        } catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) {
            return string.Empty;
        }
    }

    private static double? Temperature(string path) {
        return int.TryParse(Text(path), NumberStyles.Integer, CultureInfo.InvariantCulture, out var milli)
            ? Math.Round(milli / 1000.0, 1)
            : null;
    }
}
