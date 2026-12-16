# New-host onboarding prompt

`bin/hm onboard --host <name>` fills this template from the live config and
prints it. Paste the printed block into the fresh host's agent. Rendering
writes nothing on this host, and no host name lives in this file: every value
comes from the command line or the config.

1. `hm onboard --host <name>` uses the host slug you name, or `host_name` from
   the config when it is set. A container id is refused.
2. `{{config_path}}` is this host's config path pattern, so the fresh agent
   writes its config to the same layout under its own shared root.
3. `{{shared_root}}` and `{{hosts_repo}}` come from the config paths and the
   hosts remote; the template never names a target host.

<!-- template:start -->
Sen `{{host}}` hostundaki OpenBot ajanısın. Bu hostu ekibin standart host düzenine getirmen gerekiyor. GitHub'daki openbot-skills ve `{{hosts_repo}}` repolarına erişimin var.

1. openbot-skills reposunu kendi çalışma alanında developer/openbot-skills altına klonla; zaten varsa git pull ile güncelle. İçindeki skills/host-manager ve skills/repo-workspace-gate klasörlerini OpenBot'un yerel skill kütüphanesine ekleyip kendine kur (varsa güncelle), sonra host-manager SKILL.md dosyasını oku ve oradaki adımları izle. Kendi klonunda `python3 .agents/skills/repo-workspace-gate/scripts/hook.py install openbot-skills` ile commit kapısını kur.

2. Host-manager kurulumunu yap:
   python3 .agents/skills/host-manager/scripts/setup.py
   Config `{{config_path}}` altında oluşmalı. Gerekirse --shared-root `{{shared_root}}` kullan. Setup directives için ASK: satırı basarsa bana sor: boş iskeletle mi başlayalım yoksa mevcut sample'dan mı kopyalayalım? Yanıtıma göre --directives empty veya --directives sample:<ad> ile çalıştır; benim verdiğim özel metin varsa onu direktif dosyasına yaz.

3. Kurulumdan sonra:
   bin/hm apply
   bin/hm verify --json
   verify çıkışı 0 ve drift sayısı 0 olmalı. Kalan owner maddelerini hemen bana taşımadan önce references/owner-fixes.md dosyasındaki imtiyazsız çözümleri kendin dene. Örneğin gh'yi sudo olmadan ~/.local/bin altına kur, gh auth status ile oturumu kontrol et; sadece sudo, gizli bilgi veya benim kararım gereken gerçek engelleri tam komut ve hata çıktısıyla bana yaz.

4. `{{hosts_repo}}` reposunu `{{shared_root}}/{{hosts_repo}}` altına klonla, varsa güncelle, ve hostu kendi host adınla kaydet:
   bin/hm register --name {{host}} --remote {{hosts_remote}} --push
   hosts/{{host}}/host.json dosyası ilk kayıtta boş repos ve accounts ile yazılmalı. Commit atarken kendi imzanı kullan: kullanıcı adı kendi ajan adın, e-posta adresi <ajan-adın>@{{host}}.cemcakirlar.com olsun. Sahibin imzasını kullanma.

5. Sonuçta bana kısa bir rapor ver: config yolu, hm verify çıkışı ve sayıları, host.json yolu, push edilen commit, kapanan owner maddeleri. Takıldığın bir şey varsa tam hata mesajını yaz.
<!-- template:end -->
