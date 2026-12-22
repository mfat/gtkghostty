/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Copyright 2026 mFat <newmfat@gmail.com> and the gtkghostty contributors
 */
/* A conpty.dll for the tests: Windows' own pseudo console, whose close takes
 * DELAY_MS longer (cl /LD /DDELAY_MS=500 slow_conpty.c /Fe:conpty.dll). */
#include <windows.h>

typedef HRESULT (WINAPI *CreateFn) (COORD, HANDLE, HANDLE, DWORD, void **);
typedef HRESULT (WINAPI *ResizeFn) (void *, COORD);
typedef void (WINAPI *CloseFn) (void *);

static void *
inbox (const char *name)
{
  return (void *) GetProcAddress (GetModuleHandleW (L"kernel32.dll"), name);
}

__declspec (dllexport) HRESULT WINAPI
ConptyCreatePseudoConsole (COORD size, HANDLE input, HANDLE output, DWORD flags, void **console)
{
  return ((CreateFn) inbox ("CreatePseudoConsole")) (size, input, output, flags, console);
}

__declspec (dllexport) HRESULT WINAPI
ConptyResizePseudoConsole (void *console, COORD size)
{
  return ((ResizeFn) inbox ("ResizePseudoConsole")) (console, size);
}

__declspec (dllexport) void WINAPI
ConptyClosePseudoConsole (void *console)
{
  Sleep (DELAY_MS);
  ((CloseFn) inbox ("ClosePseudoConsole")) (console);
}
