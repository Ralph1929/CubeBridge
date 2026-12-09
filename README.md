# CubeBridge

把 STM32CubeMX 的 `.ioc` 当唯一事实源，自动在嘉立创EDA生成可打样的原理图，并用网表与 `main.h` 反向校验引脚。

当前状态：**工作包 0（环境与可行性验证）未通过，项目暂停在门口**，原因与待确认事项见 `docs/cli-notes.md`。

技术栈：Python 3.13，解析 `.ioc` → 引脚契约表 → 模板生成 → 嘉立创EDA CLI → 三验闭环。
第一版只做 STM32F103C8T6 / LQFP48，只做原理图，不做 PCB 布线，不做反向同步。
