# MCP مدیریت امن Ubuntu 24.04

این بسته یک **نسخه اولیه محدود و امن** است؛ سرور با کاربر غیر root اجرا می‌شود و ابزار اجرای آزادانه shell، نوشتن/حذف فایل، حذف دیتابیس یا مدیریت آزاد Docker ندارد.

## پیش‌نیاز DNS و شبکه
1. در DNS دامنه `mcp2.88promax.ir` یک رکورد `A` به IPv4 عمومی VPS بسازید.
2. اگر IPv6 دارید، رکورد `AAAA` فقط در صورت پیکربندی صحیح IPv6 اضافه کنید.
3. پورت‌های TCP `80` و `443` را در فایروال ارائه‌دهنده و UFW باز کنید.
4. مطمئن شوید پورت 80/443 توسط سرویس دیگری اشغال نشده است.

## نصب
فایل ZIP را روی سرور منتقل و Extract کنید، سپس:

```bash
cd server-mcp-ubuntu
chmod +x install.sh
bash install.sh
```

اسکریپت Python، MCP SDK سری v1، Uvicorn و Caddy را نصب می‌کند؛ توکن تصادفی می‌سازد و سرویس systemd را فعال می‌کند. Caddy گواهی TLS را خودکار می‌گیرد، مشروط به اینکه DNS و پورت‌های 80/443 درست باشند.

## بررسی
```bash
systemctl status server-mcp --no-pager
systemctl status caddy --no-pager
journalctl -u server-mcp -n 100 --no-pager
curl -fsS https://mcp2.88promax.ir/healthz
```

آدرس MCP:
`https://mcp2.88promax.ir/mcp`

## احراز هویت
توکن در `/etc/server-mcp.env` ذخیره شده و دسترسی فایل آن محدود به root است:
```bash
sudo cat /etc/server-mcp.env
```
توکن را در چت، Git، لاگ یا فایل عمومی قرار ندهید. برای تعویض توکن:
```bash
sudo sed -i 's/^MCP_BEARER_TOKEN=.*/MCP_BEARER_TOKEN='"$(openssl rand -hex 32)"'/' /etc/server-mcp.env
sudo systemctl restart server-mcp
```

## ابزارهای موجود در این نسخه
- `system_status`: CPU، RAM، Disk، Load و uptime
- `list_services`: وضعیت سرویس‌های allowlist
- `service_logs`: لاگ محدود سرویس‌های allowlist
- `read_server_file`: فقط خواندن فایل از مسیرهای مجاز
- `docker_overview`: مشاهده Docker در صورت نصب بودن
- `webserver_config_test`: تست تنظیمات Nginx یا Apache
- `service_restart`: در این نسخه عمداً غیرفعال است تا سیاست sudo محدود و بازبینی‌شده تعریف شود.

## نکات امنیتی مهم
- کاربر `mcp` عضو گروه `docker` نیست. افزودن آن به گروه docker عملاً امتیاز root می‌دهد.
- هیچ ابزار `run_shell(command)` یا اجرای رشته shell وجود ندارد.
- مسیر فایل‌ها فقط خواندنی است و باید زیر ریشه‌های allowlist باشد.
- این starter از یک Bearer token ثابت استفاده می‌کند. برخی رابط‌های رسمی Claude/ChatGPT ممکن است برای Custom Connector به OAuth نیاز داشته باشند یا امکان وارد کردن Bearer دلخواه را ندهند. در آن حالت باید لایه OAuth 2.1 / identity provider اضافه شود؛ صرف داشتن URL به معنی اتصال موفق UI نیست.
- برای ChatGPT، دسترسی مستقیم Custom MCP به پلن و قابلیت‌های حساب وابسته است. پلن Free لزوماً امکان افزودن Custom MCP در رابط ChatGPT را ندارد. استفاده از OpenAI API/Responses API مسیر جداگانه‌ای است.
- پیش از فعال کردن ابزارهای تغییردهنده، backup، allowlist، least privilege و تأیید انسانی پیاده‌سازی شود.

## باز کردن UFW (در صورت استفاده)
ابتدا مطمئن شوید SSH مجاز است:
```bash
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw enable
ufw status verbose
```

## Docker
Docker در این بسته نصب خودکار نمی‌شود. ابتدا نیاز و مدل دسترسی را مشخص کنید. اتصال مستقیم MCP به `/var/run/docker.sock` یا افزودن کاربر `mcp` به گروه `docker` خطرناک است و می‌تواند دسترسی root-equivalent بدهد. برای کنترل محدود، از Docker socket proxy با endpointهای allowlist یا daemon rootless استفاده کنید.

## عیب‌یابی
- خطای TLS: DNS و دسترسی ورودی 80/443 را بررسی کنید: `journalctl -u caddy -n 100`.
- خطای 421: hostname باید در `TransportSecuritySettings.allowed_hosts` باشد.
- خطای 401: توکن ارسالی باید در هدر `Authorization: Bearer ...` باشد.
- خطای سرویس: `journalctl -u server-mcp -n 100 --no-pager`.
