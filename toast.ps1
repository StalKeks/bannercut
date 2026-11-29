$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
$identity = 'HKCU:\Software\Classes\AppUserModelId\BannerCut'
New-Item -Path $identity -Force > $null
New-ItemProperty -Path $identity -Name DisplayName -Value BannerCut -PropertyType String -Force > $null
New-ItemProperty -Path $identity -Name ShowInSettings -Value 1 -PropertyType DWord -Force > $null
$escaped = [System.Security.SecurityElement]::Escape($env:BANNERCUT_NOTICE)
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml('<toast><visual><binding template="ToastGeneric"><text>BannerCut</text><text>' + $escaped + '</text></binding></visual><audio silent="true"/></toast>')
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
$toast.Tag = 'queue-complete'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('BannerCut').Show($toast)
