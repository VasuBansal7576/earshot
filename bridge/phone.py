"""Explicit, temporary LAN remote. Only the controller and its WS, never SSH, PCM or files."""
import argparse, asyncio, ipaddress, os, secrets, socket, sys
from aiohttp import web, ClientSession, WSMsgType
import qrcode

def address():
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        s.connect(('192.0.2.1', 9))
        return s.getsockname()[0]

async def main(host,port):
    addr=ipaddress.ip_address(host)
    if addr.version!=4 or not addr.is_private or addr.is_unspecified or addr.is_link_local:
        raise SystemExit('Choose a specific private IPv4 interface or loopback')
    token=secrets.token_urlsafe(24)
    base=f'/{token}/'
    authority=f'{host}:{port}'
    async with ClientSession() as client:
        async def handle(request):
            if request.host!=authority or request.query_string:raise web.HTTPForbidden()
            if request.path==base:
                async with client.get('http://127.0.0.1:7001/',allow_redirects=False) as page:
                    if page.status!=200:raise web.HTTPBadGateway()
                    return web.Response(body=await page.read(),content_type='text/html',charset='utf-8',
                        headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer',
                                 'X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'self'; img-src 'self' data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self' ws://"+authority})
            if request.headers.get('Origin')!='http://'+authority:raise web.HTTPForbidden()
            async with client.ws_connect('http://127.0.0.1:7001/ws',max_msg_size=8192) as guest:
                phone=web.WebSocketResponse(max_msg_size=256,heartbeat=15)
                await phone.prepare(request)
                async def forward(src,dst):
                    async for msg in src:
                        if msg.type!=WSMsgType.TEXT:break
                        await dst.send_str(msg.data)
                tasks=[asyncio.create_task(forward(phone,guest)),asyncio.create_task(forward(guest,phone))]
                try:await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for t in tasks:t.cancel()
                    await asyncio.gather(*tasks,return_exceptions=True)
                    await phone.close()
                return phone
        app=web.Application()
        app.router.add_get(base,handle)
        app.router.add_get(base+'ws',handle)
        runner=web.AppRunner(app,access_log=None)
        await runner.setup()
        await web.TCPSite(runner,host,port).start()
        try:
            url='http://'+authority+base
            if sys.stdout.isatty():
                code=qrcode.QRCode(border=2);code.add_data(url);code.make()
                code.print_ascii(invert=True)
            print(url,flush=True)
            print('Trusted Wi-Fi only. HTTP is unencrypted. Anyone with this link can change the mix and run faults. Ctrl+C disconnects.',flush=True)
            await asyncio.Event().wait()
        finally:await runner.cleanup()
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--host')
    parser.add_argument('--port',type=int,default=7180)
    args=parser.parse_args()
    try:asyncio.run(main(args.host or address(),args.port))
    except KeyboardInterrupt:pass
