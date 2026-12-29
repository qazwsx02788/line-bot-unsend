# 聚樂所｜LINE 群組助手

輸入「選單」開啟 Flex 卡片。群組需由機器人管理員先輸入「開通」。個人聊天可以直接查詢、記帳、翻譯與擲骰子。

[六頁圖解手冊](static/guide.pdf) · [網頁遊戲廳單人試玩](https://line-bot-unsend.onrender.com/club) · 動畫範例 [擲骰子](static/roll/6.mp4) · [妞妞](https://line-bot-unsend.onrender.com/play/demo/sAhTdJcQsK.mp4) · [推筒子](https://line-bot-unsend.onrender.com/play/demo/m1m9.mp4)

| 用途 | 直接輸入 |
|---|---|
| 查詢 | 金價、日幣、天氣、天氣台北 |
| 翻譯 | 泰 你好、中 สวัสดี |
| 開局 | 玩推、玩牛、骰子、試牌（推筒子單次試玩） |
| 網頁遊戲 | 百家樂、遊戲廳 |
| 玩家 | 押100、開牌、退注、牌桌、牌數 |
| 莊家 | 封盤、開放下注、開牌、收牌、洗牌、下莊 |
| 記帳 | 記 小明 小美 100、還 小明 小美 40、查帳、明細 |
| 聊天 | 暫存說明、同意暫存、取消暫存、抓 |
| 管理員 | 開通、停用、封鎖 @成員、解黑 @成員、清帳 |
| 僅擁有者可調整的設定 | 設定、音效開、音效關、泰翻開、泰翻關、網頁開、網頁關 |
| 擁有者 | 新增管理員 @成員、移除管理員 @成員、私訊「備份」 |

只有機器人擁有者能在群組或私訊中使用設定。群組中的卡片所有人都看得見，機器人會在每次操作時核對實際點擊者的 LINE 身分。個人暫存同意與取消由每位成員自行決定。

舊版驚嘆號指令仍能使用。所有遊戲僅使用群組點數，不串接金流。聊天室的推筒子與妞妞開牌逾時會按原下注點數判輸。誤觸、重複開牌及非莊家操作只顯示提醒，不會另扣罰款。聊天室牌桌在下莊時寫入公帳。

## 網頁牌桌

1. 在已開通的 LINE 群組輸入「百家樂」，每位成員各自點「私訊入桌」並送出預填指令。若按鈕無法開啟，複製卡片上的「入桌」及代碼私訊機器人。群組邀請有效 30 分鐘。
2. 機器人依 LINE 群組成員資料驗證身分，再私訊個人入場券，5 分鐘內有效、限用一次，請勿轉傳。連線有效 2 小時。點選籌碼或坐莊後讓網頁播放音效，手機須開啟媒體音量。
3. 每群限一張網頁牌桌。先選遊戲再按「我要坐莊」，桌主負責收付，不能下注。其餘玩家各選一區及整數點數，可在封盤前改注或退注。桌主封盤後按開牌，全桌自動比牌，每局直接寫入公帳。桌主可按「結束牌桌」，15 分鐘未操作會自動散桌，未開的注取消。機器人擁有者指令「網頁關」撤銷本群入場券與連線並散桌，保留公帳與聊天室功能。
4. 百家樂使用 8 副共 416 張，每靴開始先亮一張，再依亮牌燒 1 至 10 張。切牌置於距尾端 14 張處，碰到切牌完成當局後再發最後一局，若切牌在局首就是最後一局。重新坐莊沿用原靴。同花色點數每靴最多 8 張。可用「牌數」查詢。補牌及牌數參考[威尼斯人百家樂說明](https://www.venetianlasvegas.com/resort/casino/table-games/how-to-play-baccarat.html)。
5. 莊贏賠 0.95 倍，閒贏賠 1 倍，和贏賠 8 倍且莊閒注退回。例如押莊 50 點贏得 47.5 點，桌主留下 2.5 點，僅記 47.5 點。記帳與還款支援兩位小數。妞妞與推筒子沿用聊天室的各自牌堆和倍率，同一副牌不能同時用於兩桌。骰子不記帳。
6. 私訊「遊戲廳」或直接開啟 `/club` 進入單人試玩。練習由電腦坐莊，暫存於單一服務程序，與群組帳本和牌堆完全分開。備份不含網頁連線、入場券、未開的注或臨時牌桌，保留牌堆與已結算公帳。

## 牌數、音效與公帳

- 每個聊天室分開保存妞妞的 52 張撲克牌和推筒子的 40 張牌（一到九筒、白板各四張）。輸入「牌數」查看各副進度。手動洗牌只洗未發出的牌。下莊、換莊、切換遊戲與單次試牌都會保留該聊天室的剩牌。
- 莊家開牌時固定所有人的手牌，沒翻牌也算已發。剩牌不夠一局時，先發完尾牌再從新副補足。同局不會發出相同花色點數的撲克牌，同種筒子不超過四張。新副中與尾牌對應的牌留在牌堆供後續回合使用。
- 擲骰子、妞妞和推筒子會將動畫和音效放在同一張結果卡內，不另傳語音。設定沿用原有選擇，新聊天室預設有聲。只有擁有者可用「音效開」或「音效關」決定新動畫是否含聲音。手機可在 LINE 的「設定 → 照片⋅影片 → 自動播放影片」調整播放方式。裝置可能靜音或需要點影片，電腦版 LINE 需手動播放。詳見 [LINE 影片播放說明](https://developers.line.biz/en/docs/messaging-api/create-flex-message-including-video/#playback-behavior)。
- 影片只呈現已翻開的牌或擲出的點數，另有同一結果的靜態預覽和文字。重播不會重新發牌。沒開桌時可輸入「試牌」或「推筒子」看兩手牌，會使用四張剩牌，沒有輸贏入帳。
- 查帳會把同一群、同兩人的手動帳目、還款和已下莊的遊戲帳目相抵。相等結清，餘額只顯示一個方向。輸入「明細」可翻頁查看原始紀錄。不同群組與第三人的債務不相抵。

## 部署

Python 3.11 以上，執行 `python -m pip install -r requirements.txt`，再執行 `python -m gunicorn app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4`。LINE Webhook 使用 HTTPS 的 `/callback`。修改設定後請檢查 `/health`。

遊戲卡使用 LINE Flex 影片。伺服器需允許 HTTPS 範圍請求並能執行 imageio-ffmpeg 內含的 FFmpeg。影片在 LINE 讀取時產生並快取，保留 webhook 執行緒供其他玩家開牌。正式牌面連結有簽章，僅帶已開牌面和音效選項，不含身分資料。要重製美術素材，可在有 Arial Bold 的 Windows 開發環境另裝 numpy，從儲存庫根目錄依次執行 `python tools/paint.py`、`python tools/roll.py`。部署時直接使用已匯出的素材。

| 環境變數 | 設定 |
|---|---|
| CHANNEL_ACCESS_TOKEN、CHANNEL_SECRET | 使用 LINE Messaging API 憑證。勿寫入 Git |
| OWNER_ID | 機器人擁有者的 LINE 使用者 ID |
| REDIS_URL | Render Key Value 的內部連線。無此設定時本機用 BOT_DB 指向 SQLite |
| API_PASSWORD | 控制台專用的隨機密碼。未設則拒絕所有控制台請求 |
| BACKUP_KEY | 用 cryptography 的 Fernet.generate_key() 生成，需另外保管。遺失就無法解密舊備份 |
| PUBLIC_URL | HTTPS 公開網址。Render 預設採用 RENDER_EXTERNAL_URL |
| LIFF_ID | 選填。預設透過私訊領票。若要加上 LIFF 直接入場，使用相同 Provider 的 LINE Login 頻道，Full、openid、profile，端點設為 PUBLIC_URL 加 /club/。伺服器會向 LINE 驗證 ID token 與群組身分 |
| GOOGLE_TRANSLATE_KEY | 選填。未設時會使用 MyMemory 做中泰互譯，少量問候語直接在本機處理 |

## 資料與備份

免費 Key Value 能跨網站重新部署保存資料，但該資料服務本身重啟會失去內容。正式長期保存請改用有持久化及備份的 Redis 相容服務。群組開通狀態、黑名單、牌桌、帳本均使用同一份交易快照，適用於小型群組。重啟前請完成牌局、私訊「備份」，妥善保存加密檔及獨立的 BACKUP_KEY。舊版程序的記憶體資料無法自動移轉。

控制台相容原本的 POST /api/control，以 JSON 傳入 password、command 和 payload。支援 get_status、blacklist_add、blacklist_remove、broadcast、reset_game、backup 和 restore。broadcast 只寄給已開通群組。restore 需要 payload.backup 填入備份檔中的加密字串，且 payload.confirm 為 RESTORE。預設只接受空資料庫。覆寫現有資料前先另存備份，然後才可明確指定 payload.replace 為 true。

收回暫存預設關閉。個人同意後才處理其普通文字及圖片，限本聊天室，10 分鐘到期，最多暫存 100 則和 30 則已收回訊息。圖片限 5 MB 內，會縮圖。備份排除暫存、個人同意紀錄與下載連結。請遵循 [LINE 對收回訊息的建議](https://developers.line.biz/en/docs/messaging-api/receiving-messages/#processing-on-receipt-of-unsend-event)，先告知所有群組成員。一般中文聊天不送翻譯服務。開啟泰翻中時，含泰文字母的句子會傳給翻譯服務。

## 資料來源與測試

金價每次重新請求[黃金價格資訊站](https://www.goldlegend.com/tw/price)，交叉核對台灣日期、價目列和單位。主要來源無當日可驗證資料時才改查[久久銀樓桃園黃金條塊](https://99golden.tw/)每錢起價。兩者皆無當日資料就不報價。這是商家當日牌告，並非即時成交價。匯率採[比率網](https://www.findrate.tw/JPY/)臺銀現鈔賣出與 [Frankfurter](https://frankfurter.dev/) 參考匯率。天氣使用 [Open-Meteo](https://open-meteo.com/)。

執行 `python -m pip install -r requirements-test.txt` 和 `python -m pytest -q`。測試使用替身與暫存資料庫，不向 LINE 發送訊息。控制台 verify_line 透過 LINE 官方驗證 API 檢查卡片格式與 Webhook 設定，不會向任何聊天室推送訊息。
