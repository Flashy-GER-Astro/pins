global using NUnit.Framework;
using NINA.Core.Utility;

[SetUpFixture]
public class Init {
    [OneTimeSetUp]
    public void LoadAllNativeDlls() {
        var linux = OperatingSystem.IsLinux();
        DllLoader.LoadDll(Path.Combine("SOFA", linux ? "libsofa_c.so" : "SOFAlib.dll"));
        DllLoader.LoadDll(Path.Combine("NOVAS", linux ? "libnovas_c.so" : "NOVAS31lib.dll"));
    }
}
