package io.github.deba608.debloatkit;
import io.github.deba608.debloatkit.ShellResult;

interface IShellService {
    ShellResult exec(String command, long timeoutMs) = 0;
    void destroy() = 16777114;
}
