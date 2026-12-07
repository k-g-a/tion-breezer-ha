# Состояние нагрева в интерфейсе управления

[English](heating-status.md)

Дополнительный модуль показывает **Защита от замерзания**, **Нагрев до заданной температуры** или **Нагрев (причина неизвестна)**, пока работает нагреватель. В диалоге устройства и на карточке панели модуль использует данные диагностического датчика **Состояние нагрева**.

## Копирование модуля

Скачайте файл [tion-breezer-heating-status.js](tion-breezer-heating-status.js) в исходном виде и поместите его в папку `www` рядом с `configuration.yaml` Home Assistant. При необходимости создайте папку `www`. Путь к ней зависит от того, как вы открываете файлы Home Assistant.

| Способ доступа к файлам | Куда скопировать файл |
| --- | --- |
| Home Assistant OS, FileBrowser Quantum или другое приложение с конфигурацией Home Assistant в `/homeassistant` | `/homeassistant/www/` |
| Home Assistant OS, File editor, Studio Code Server или терминал с конфигурацией Home Assistant в `/config` | `/config/www/` |
| Home Assistant OS, общий ресурс Samba | Папка `www` в ресурсе `config`, например `\\homeassistant\config\www` в Windows |
| Home Assistant Container, доступ с хоста | Папка `www` внутри каталога хоста, смонтированного в контейнере как `/config` |
| Другая установка или собственная точка монтирования | Папка `www` рядом с `configuration.yaml`, который использует ваша установка |

Проверьте, что `configuration.yaml` находится в родительском каталоге `www`. Во всех случаях Home Assistant отдаёт файл по адресу `/local/tion-breezer-heating-status.js`. Если папку `www` только что создали, перезапустите Home Assistant. [Поиск каталога конфигурации](https://www.home-assistant.io/docs/configuration/#to-find-the-configuration-directory) · [Точки монтирования приложений](https://contributors.home-assistant.io/apps/reference/configuration/) · [Раздача файлов интерфейса](https://contributors.home-assistant.io/frontend/custom-ui/resources/#serve-the-file)

Если модуль уже установлен, замените файл JavaScript в папке `www` и поменяйте `?v=2` на `?v=3` везде, где зарегистрирован его URL. После изменения `frontend.extra_module_url` перезапустите Home Assistant, затем обновите страницу в браузере или приложении. Используйте прежние идентификаторы сущностей климата и датчика.

## Диалог «Подробнее» в комнате или на странице устройства

Этот вариант подходит, если вы открываете шкалу температуры нажатием на сущность климата. Причина нагрева появляется внутри шкалы, сразу под заданной температурой. Текущая температура отображается вверху диалога. Если внутри шкалы нет свободной второй строки, причина нагрева отображается под шкалой.

1. Добавьте модуль и параметры сущности в `configuration.yaml`. Подставьте идентификаторы климатической сущности и датчика **Состояние нагрева** одного и того же бризера 4S. Если разделы `frontend` и `homeassistant` уже есть, добавьте параметры в них.

   ```yaml
   frontend:
     extra_module_url:
       - /local/tion-breezer-heating-status.js?v=3

   homeassistant:
     customize:
       climate.breezer_living_room:
         custom_ui_more_info: tion-breezer-more-info-climate
         tion_heating_status_entity: sensor.breezer_living_room_heating_status
   ```

2. Перезапустите Home Assistant и обновите страницу в браузере или приложении Home Assistant. Модуль загружается для всех пользователей. Настройка применяется только к перечисленным климатическим сущностям.

## Карточка «Термостат» на редактируемой панели

Если модуль уже загружается через `frontend.extra_module_url`, добавьте элемент из примера ниже в настройки карточки. Если модуль нужен только на панели, добавьте `/local/tion-breezer-heating-status.js?v=3` как **модуль JavaScript** в разделе **Настройки → Панели → Ресурсы**. Если ресурсы Lovelace уже задаются в YAML, добавьте этот URL с `type: module` в существующий список. После регистрации модуля обновите панель. [Настройка ресурсов Home Assistant](https://contributors.home-assistant.io/frontend/custom-ui/resources/)

```yaml
type: thermostat
entity: climate.bedroom_breezer
features:
  - type: custom:tion-breezer-heating-status
    entity: sensor.bedroom_breezer_heating_status
  - type: climate-hvac-modes
  - type: climate-preset-modes
  - type: climate-fan-modes
```

Причина нагрева отображается под шкалой каждой карточки «Термостат», в которой добавлен этот элемент. [Настройка карточки термостата](https://www.home-assistant.io/dashboards/thermostat/)
