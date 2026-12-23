from django.utils import timezone

from configmanager.models import PlatformChoices

from .base import DriverResult, NetworkDriver


class SimulatedDriver(NetworkDriver):
    """
    Built-in simulator driver for Arista EOS, Cisco IOS, and Cisco IOS XE.
    Stores and updates the device's running_config in the database so the full
    CloudVision workflow (assign -> task -> diff -> CC approval -> execution)
    can be tested end-to-end without physical hardware.
    """

    def _platform_banner(self) -> str:
        if self.device.platform == PlatformChoices.EOS:
            return f"Arista EOS {self.device.os_version or '4.32.1F'} ({self.device.model or 'DCS-7050SX3'})"
        if self.device.platform == PlatformChoices.IOSXE:
            return f"Cisco IOS XE {self.device.os_version or '17.12.3a'} ({self.device.model or 'C9300-48P'})"
        return f"Cisco IOS {self.device.os_version or '15.2(7)E'} ({self.device.model or 'WS-C2960X'})"

    def test_connection(self) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        return DriverResult(
            success=True,
            message=f"Connexion simulée réussie vers {self.device.hostname}",
            log=(
                f"[{ts}] [SIMULATOR] Connexion vers {self.device.management_ip}\n"
                f"[{ts}] [SIMULATOR] Plateforme détectée : {self._platform_banner()}\n"
                f"[{ts}] [SIMULATOR] Statut : OK"
            ),
            metadata={"mode": "simulated", "platform": self.device.platform},
        )

    def get_running_config(self) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        current = self.device.running_config or ""
        return DriverResult(
            success=True,
            message=f"Configuration courante récupérée (simulateur) depuis {self.device.hostname}",
            running_config=current,
            log=f"[{ts}] [SIMULATOR] show running-config ({len(current.splitlines())} lignes)",
        )

    def apply_config(self, config_text: str) -> DriverResult:
        ts = timezone.now().strftime("%Y-%m-%d %H:%M:%S UTC")
        if "__SIMULATE_ERROR__" in (config_text or ""):
            return DriverResult(
                success=False,
                message="Erreur simulée lors de l'application de la configuration",
                error="SyntaxError simulée: directive __SIMULATE_ERROR__ détectée",
                log=(
                    f"[{ts}] [SIMULATOR] Connexion à {self.device.hostname} ({self.device.management_ip})\n"
                    f"[{ts}] [SIMULATOR] Validation de la session de configuration...\n"
                    f"[{ts}] [SIMULATOR] ERREUR: % Invalid input detected at '__SIMULATE_ERROR__'\n"
                    f"[{ts}] [SIMULATOR] Session annulée (abort), aucune modification appliquée."
                ),
            )

        lines = [line for line in (config_text or "").splitlines() if line.strip() and not line.strip().startswith("!")]
        if self.device.platform == PlatformChoices.EOS:
            transcript = [
                f"[{ts}] [SIMULATOR] SSH/eAPI session -> {self.device.hostname} ({self.device.management_ip})",
                f"[{ts}] {self.device.hostname}#configure session ncm-session",
                f"[{ts}] {self.device.hostname}(config-s-ncm)# ... ({len(lines)} commandes appliquées)",
                f"[{ts}] {self.device.hostname}(config-s-ncm)#commit",
                f"[{ts}] {self.device.hostname}#write memory",
                f"[{ts}] Copy completed successfully.",
            ]
        else:
            transcript = [
                f"[{ts}] [SIMULATOR] SSH session -> {self.device.hostname} ({self.device.management_ip})",
                f"[{ts}] {self.device.hostname}#configure terminal",
                f"[{ts}] Enter configuration commands, one per line. End with CNTL/Z.",
                f"[{ts}] {self.device.hostname}(config)# ... ({len(lines)} commandes appliquées)",
                f"[{ts}] {self.device.hostname}(config)#end",
                f"[{ts}] {self.device.hostname}#write memory",
                f"[{ts}] Building configuration... [OK]",
            ]

        return DriverResult(
            success=True,
            message=f"Configuration appliquée avec succès sur {self.device.hostname} (mode simulé)",
            running_config=config_text or "",
            log="\n".join(transcript),
        )
