import { useI18n } from "../i18n/useI18n";

function OtherApps() {
    const { t } = useI18n();

    const apps = [
        {
            name: "DriveSync",
            body: t("otherApps.drivesync"),
            action: t("otherApps.drivesyncAction"),
            icon: "./apps/drivesync.svg",
            href: "https://drivesync-org.github.io/",
        },
        {
            name: "GTasks",
            body: t("otherApps.gtasks"),
            action: t("otherApps.gtasksAction"),
            icon: "./apps/gtasks.png",
            href: "https://flathub.org/apps/io.github.rafatosta.gtasks",
        },
    ];

    return (
        <section aria-labelledby="other-apps-title" className="border-t border-hairline bg-background">
            <div className="mx-auto max-w-6xl px-6 py-14">
                <h2 id="other-apps-title" className="text-xl font-semibold tracking-tight">
                    {t("otherApps.title")}
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                    {t("otherApps.description")}
                </p>

                <ul className="mt-6 grid grid-cols-1 gap-5 md:grid-cols-2">
                    {apps.map((app) => (
                        <li key={app.name}>
                            <a
                                href={app.href}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="group flex h-full items-start gap-4 rounded-xl border border-border bg-card/40 p-5 transition-colors hover:bg-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            >
                                <img
                                    src={app.icon}
                                    alt=""
                                    width={48}
                                    height={48}
                                    loading="lazy"
                                    className="size-12 shrink-0"
                                />
                                <div>
                                    <h3 className="text-[15px] font-semibold tracking-tight">
                                        {app.name}
                                    </h3>
                                    <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
                                        {app.body}
                                    </p>
                                    <span className="mt-3 inline-flex text-sm font-medium">
                                        {app.action} →
                                    </span>
                                </div>
                            </a>
                        </li>
                    ))}
                </ul>
            </div>
        </section>
    );
}

export default OtherApps;
