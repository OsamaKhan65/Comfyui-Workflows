import json
import uuid
import time
import urllib.request
import urllib.parse
import copy

class BaseUtils:
    def __init__(self, workflow_path, ip, port, poll_interval, timeout):
        self.server = f"{ip}:{port}"
        self.poll_interval = poll_interval
        self.timeout = timeout
        with open(workflow_path) as f:
            self.workflow = json.load(f)

    def _upload_image(self, file_data):
        boundary = uuid.uuid4().hex
        body = b""
        body += f"--{boundary}\r\n".encode()
        body += f'Content-Disposition: form-data; name="image"; filename="{str(uuid.uuid4())}.png"\r\n'.encode()
        body += b"Content-Type: application/octet-stream\r\n\r\n"
        body += file_data + b"\r\n"
        body += f"--{boundary}\r\n".encode()
        body += b'Content-Disposition: form-data; name="overwrite"\r\n\r\n'
        body += b"true\r\n"
        body += f"--{boundary}--\r\n".encode()

        req = urllib.request.Request(f"http://{self.server}/upload/image", data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        resp = json.loads(urllib.request.urlopen(req).read())
        name = resp["name"]
        subfolder = resp.get("subfolder", "")
        return f"{subfolder}/{name}" if subfolder else name

    def _run_workflow(self, workflow):
        payload = {"prompt": workflow, "client_id": str(uuid.uuid4())}
        req = urllib.request.Request(f"http://{self.server}/prompt", data=json.dumps(payload).encode())
        prompt_id = json.loads(urllib.request.urlopen(req).read())["prompt_id"]
        
        start = time.time()
        while True:
            with urllib.request.urlopen(f"http://{self.server}/history/{prompt_id}") as r:
                history = json.loads(r.read())
            if prompt_id in history:
                break
            if time.time() - start > self.timeout:
                raise TimeoutError(f"Workflow did not finish within {self.timeout}s")
            time.sleep(self.poll_interval)
        
        for node_output in history[prompt_id]["outputs"].values():
            if "images" in node_output:
                for img in node_output["images"]:
                    img_data = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img["subfolder"], "type": img["type"]})
                    with urllib.request.urlopen(f"http://{self.server}/view?{img_data}") as r:
                        return r.read()

        raise RuntimeError("Workflow finished but produced no image output.")

class ComfyImageEdit(BaseUtils):
    def __init__(self, workflow_path, switch_node_id, prompt_node_id, image_node_id, ip="127.0.0.1", port=8188, poll_interval=1.0, timeout=600):
        super().__init__(workflow_path, ip, port, poll_interval, timeout)
        self.switch_node_id = str(switch_node_id)
        self.prompt_node_id = str(prompt_node_id)
        self.image_node_id = str(image_node_id)

    def run_workflow(self, user_prompt, img_data, preserve_dimensions=True):
        server_filename = self._upload_image(img_data)

        workflow = copy.deepcopy(self.workflow)
        workflow[self.switch_node_id]["inputs"]["switch"] = preserve_dimensions
        workflow[self.prompt_node_id]["inputs"]["text"] = user_prompt
        workflow[self.image_node_id]["inputs"]["image"] = server_filename

        return self._run_workflow(workflow)
        
class ComfyImageUpscale(BaseUtils):
    def __init__(self, workflow_path, image_node_id, ip="127.0.0.1", port=8188, poll_interval=1.0, timeout=600):
        super().__init__(workflow_path, ip, port, poll_interval, timeout)
        self.image_node_id = str(image_node_id)

    def run_workflow(self, img_data):
        server_filename = self._upload_image(img_data)

        workflow = copy.deepcopy(self.workflow)
        workflow[self.image_node_id]["inputs"]["image"] = server_filename

        return self._run_workflow(workflow)

if __name__ == "__main__":
    with open("/home/osama/Downloads/watermark2.jpeg", "rb") as f:
        img_data = f.read()

    upscaler = ComfyImageUpscale(
        workflow_path = "workflows/ldsr_upscale.json",
        image_node_id = 4,
        ip = "192.168.200.244",
        port = 8188,
    )
    out = upscaler.run_workflow(
        img_data = img_data,
    )

#     wm_remover = ComfyImageEdit(
#         workflow_path = "workflows/flux2_klein_edit_id_preservation.json",
#         switch_node_id = 370,
#         prompt_node_id = 351,
#         image_node_id = 76,
#         ip = "192.168.200.244",
#         port = 8188,
#     )
#     out = wm_remover.run_workflow(
#         user_prompt="""
# Using the provided headshot image as the sole reference, remove only the visible watermark/logo/text overlay. Preserve the original image exactly as it is in every other respect. Do not alter the person's face, facial features, skin texture, expression, gaze direction, hair, clothing, accessories, body proportions, pose, posture, lighting, shadows, colors, image composition, framing, camera angle, depth of field, background, resolution, or any other visual detail. Reconstruct only the pixels directly obscured by the watermark so they match the surrounding image naturally. Maintain pixel-perfect identity preservation and background consistency. No beautification, retouching, enhancement, style transfer, color grading, sharpening, smoothing, relighting, face modification, cropping, generation of new content, or artistic interpretation. Output should be identical to the input image except that the watermark has been cleanly removed.
# """.strip(),
#         img_data = img_data,
#         preserve_dimensions = True
#     )

    with open("result.png", "wb") as f:
        f.write(out)
