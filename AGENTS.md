# การทำงานร่วมกับผู้ใช้บนเว็บกระดาน

> **Workspace Rules:** อ่านและปฏิบัติตาม `../AGENTS.md` (`D:\Vproject\AGENTS.md`) ควบคู่กันด้วย: `h3Colab` (`:4197`) ดูแล Storyboard, H3 GPU Queue และเป็น Single Source ของ Colab Worker Notebooks (`unified_notebook.py` — รองรับทั้ง `build_unified_notebook` L4 All-in-One และ `build_dub_only_notebook` T4 Voice-Only พร้อมโมดูล `colab_lipsync_routes.py`, `colab_lipsync_pro.py`, `colab_media_routes.py`, `colab_ext_helpers.py`); ใช้ `dwb.save_json`/`dwb.read_json` สำหรับ JSON I/O; ห้ามสร้างระบบ TTS หรือ Audio Mixing แบบ local ซ้ำ (ส่งต่อไป `bdub` `:4198` และ `bstudio` `:8787/hub`)

ก่อนสร้างหรือแก้ prompt วิดีโอ ให้อ่าน [วิธีเขียน MiniMax H3](H3_PROMPT_TH.md) แล้วเปิดดู First Frame จริงของช็อต หลังบันทึกให้รัน `python dwb.py check-h3 <project>` และอ่าน raw จากกระดานเพื่อตรวจผู้พูดกับภาพ

ใช้ CLI ในโฟลเดอร์นี้กับ Python 3.10+ และ Pillow สำหรับนำรูปเข้า ทุกคำสั่งทำงานในเครื่องและคืนสถานะ JSON ทาง stdout เมื่อสำเร็จ ถ้าผิดพลาดจะคืน exit code ที่ไม่ใช่ศูนย์ ใช้ `python dwb.py --help` และ `python dwb.py shot --help` ดูตัวเลือก

เปิดเว็บกระดานด้วย `python app.py --open` ผู้ใช้เลือกงานจากรายการแล้วกด “ใช้กับ Agent” เพื่อระบุโฟลเดอร์ ทำงานใน projects/<slug> หรือ examples/yuna ภายใต้ workspace เดียวกับเว็บ ทุกการแก้ใช้ CLI และให้ลิงก์เว็บรูปแบบ http://127.0.0.1:4197/#projects/<slug> (ตัวอย่างยูนะใช้ #examples/yuna)

ก่อนเขียนให้รัน `python dwb.py board <project>` แล้วใช้ค่า version กับ `--if-version N` ในคำสั่งแก้ไข ถ้าฉบับเปลี่ยนให้โหลดล่าสุดและทบทวนการแก้ เพื่อไม่ทับการเปลี่ยนจากผู้ใช้ ประวัติบันทึกการแก้ผ่าน CLI เป็น Agent ผู้ใช้เปิดดูและคืนฉบับจากเว็บได้

1. ถ้าผู้เรียนขอทำงานใหม่ ให้เตรียมบทภาษาไทยตามบรีฟแล้วสร้างโปรเจกต์ในโฟลเดอร์ใหม่ ตัวอย่าง `python dwb.py new projects/story --title "เสียงที่หน้าประตู" --script "เธอเงยหน้าขึ้นเมื่อได้ยินเสียงเคาะ"` สำหรับบทหลายย่อหน้าใช้ `--script-file <ไฟล์ UTF-8>` แทน `--script`
2. เมื่อผู้เรียนเลือกรูป ให้สร้างหรือแก้การ์ดด้วยรหัสเดิม ตัวอย่าง `python dwb.py shot projects/story S01 --title "เสียงเคาะ" --image "input.png" --role character_reference --action "On the second knock, the woman turns toward the door." --camera "Hold a locked medium shot." --sound "Quiet room tone and two knocks on wood." --seconds 5 --aspect 16:9` ระบุไฟล์ที่ผู้เรียนเลือกจริงแทน input.png ใช้ character_reference กับชีต และ first_frame กับภาพเฟรมเริ่มต้น ระบบเก็บสำเนาพิกเซลในโปรเจกต์โดยตัด metadata ออก
3. ขอแก้เฉพาะจุดได้ เช่น `python dwb.py shot projects/story S01 --sound "Two soft knocks half a second apart."` สำหรับการเปลี่ยนบทใช้ `python dwb.py script <project> --script-file <draft.md> --if-version N` ส่งลิงก์กระดานเว็บให้ผู้เรียนเปิดแก้และตรวจด้วยตนเอง
4. ถ้าผู้เรียนระบุให้ส่งกลับแก้ ใช้ `python dwb.py changes projects/story --revision REV --note "ข้อแก้ไขที่ได้รับ"` ถ้าผู้เรียนรับฉบับที่ดูแล้ว จึงใช้ `python dwb.py approve projects/story --revision REV` แทน REV ด้วยรหัสบนกระดานที่ผู้เรียนตรวจจริง หากรหัสเปลี่ยน ให้เปิดฉบับใหม่ให้ตรวจ ห้ามรับแทนผู้เรียน
5. หลังรับฉบับแล้ว `python dwb.py pack projects/story` จะสร้าง reviewed-REV.zip ในโฟลเดอร์โปรเจกต์ มีบท ภาพที่ใช้งาน ข้อมูลการ์ด กระดาน และผลการตรวจ ใช้เก็บหรือส่งต่อด้วยตนเอง ไฟล์นี้ยังอยู่ในเครื่อง ผู้เรียนเป็นคนเปิด Live Colab และกดรันแต่ละเทคบนเว็บ

เปิด examples/yuna เป็นตัวอย่างบนเว็บ เริ่มงานใหม่ใน projects/ หรือโฟลเดอร์อื่นที่ผู้เรียนระบุ เก็บข้อมูลส่วนตัวและข้อมูลบัญชีออกจากบท ลิงก์ภาพ และคำกำกับ


ภาพหลักกำหนดด้วย --image และ --role เพิ่มภาพแนบหลายใบด้วย --ref ROLE LABEL FILE ซ้ำตามต้องการ รองรับ character_reference, wardrobe, first_frame, location และ prop ถ้า First Frame เป็นภาพหลักแล้วให้ใช้ภาพแนบสำหรับตัวละคร สถานที่และพร็อพ ชื่อกับบทบาทเดิมจะปรับรูปในช่องเดิม --clear-refs ใช้เฉพาะเมื่อตั้งใจแทนที่รายการภาพแนบทั้งหมด เก็บภาพต้นทางและข้อมูลลิงก์ในชุดที่ตรวจรับด้วย

ใช้ `python dwb.py graph <project>` เพื่ออ่าน ID การ์ด เส้น และ raw input ทุกช็อต ใช้ `python dwb.py connect <project> <source> S02 context --if-version N` เพื่อผูกภาพสำหรับความต่อเนื่อง หรือเปลี่ยน context เป็น input เพื่อส่งภาพให้ H3 ถอดด้วย disconnect รูปแบบเดียวกัน การ์ด FF ที่ต่อเข้า input จะกำหนด first_frame ของช็อต รูปเสริมเรียงตามลำดับใน references พิจารณา FF ของแต่ละช็อตก่อนเพิ่มชีตซ้ำ

ภาพที่แนบด้วย `--ref` เป็นเส้น input ที่ส่งเข้า H3 เสมอ คำสั่ง `connect … context` เพิ่มเส้นความต่อเนื่องแต่ไม่ถอดเส้น input เดิม ถ้าต้องการให้ชีตหรือภาพห้องเป็นความต่อเนื่องอย่างเดียว ให้รัน `python dwb.py disconnect <project> <source> <shot> input` ก่อน แล้วจึงรัน `python dwb.py connect <project> <source> <shot> context` ถ้าทำสลับลำดับ disconnect จะลบเส้น context ไปด้วย ตรวจด้วย `graph` ว่า references ของช็อตเหลือเฉพาะภาพที่ตั้งใจส่ง

เขียน camera, action และ sound ที่จะเข้า H3 เป็นอังกฤษ เก็บบทและชื่อการ์ดภาษาไทยไว้ให้ผู้เรียนอ่าน ใน action ระบุตัวคนจากตำแหน่งในภาพ ผูกชื่อผู้พูดกับ (S1) ตามด้วยกริยาพูดและ <d>[Thai] บทพูดจริง</d> เพียงครั้งเดียว คนที่ฟังเงียบให้ระบุปฏิกิริยาและท่าปาก ใส่เสียงห้องและเสียงสะท้อนใน sound ดู S02 บนกระดาน second-verse เป็นตัวอย่าง เมื่อมี FF ใบเดียว compiler จะอ้าง <Picture 1> เป็นเฟรมเปิด เมื่อเพิ่มภาพอ้างอิง เลข Picture จะเป็นของภาพอ้างอิงตามลำดับ และ FF จะเป็น the supplied first frame ให้ตรวจ raw ใหม่หลังเปลี่ยนการผูกภาพ

ผู้ช่วยเตรียมบท ภาพ และ raw input บนกระดานให้ตรวจ เก็บการกดรันไว้ให้ผู้เรียน ผู้ช่วยอ่านประวัติเทคและอินพุตที่ส่งจริงได้จาก `renders/live.json` การรับแผนหรือแพ็ก ZIP ไม่เริ่ม GPU
