const questionInput = document.querySelector("#question-input")
const sendButton = document.querySelector("#send-button")
const statusText = document.querySelector("#status")
const answerBox = document.querySelector("#answer")
//! 추천 질문 칩 버튼 선택자 추가
const sampleButtons = document.querySelectorAll(".sample-btn")

async function sendQuestion() {
    const question = questionInput.value.trim();

    console.log("입력한 질문 : ", question);

    if (question === "") {
        statusText.textContent = "질문을 입력하세요.";
        return;
    }

    //! 발로란트 챗봇 맥락에 맞게 상태 안내 문구 변경 및 중복 클릭 방지
    statusText.textContent = "패치노트 및 VCT 대회 데이터를 검색하여 분석 중입니다...";
    answerBox.textContent = "";
    sendButton.disabled = true; //! 응답 대기 중 버튼 비활성화 추가

    const requestData = {question: question};
    console.log("전송할 JSON 데이터 :", requestData);
    try {
        const response = await fetch("/ask", {
            method: "POST",
            headers: {"Content-Type" : "application/json"},
            body: JSON.stringify(requestData)
        });
        console.log("HTTP 상태 코드 : ", response.status);

        const responseData = await response.json();
        console.log("서버 응답 데이터 : ", responseData);
        if (!response.ok) {
            throw  new Error("서버 요청에 실패했습니다.")
        }
        statusText.textContent = "분석이 완료되었습니다." //! 완료 상태 문구 변경
        answerBox.textContent = responseData.answer;
    } catch (error) {
        console.error("요청 오류 : ", error);
        statusText.textContent = "오류가 발생했습니다.";
        answerBox.textContent = error.message;
    } finally {
        sendButton.disabled = false; //! 요청 종료 후 버튼 다시 활성화
    }

}

sendButton.addEventListener("click", sendQuestion);

questionInput.addEventListener("keydown", function (event) {
   if (event.key === "Enter") {
       sendQuestion();
   }
});

//! 추천 질문 버튼 클릭 시 입력창에 자동 입력 후 바로 질문 전송
sampleButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
        questionInput.value = btn.dataset.question;
        sendQuestion();
    });
});